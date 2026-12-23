"""Isolated, offline local language-model worker. No provider credentials passed in."""

import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer


def score(text, gold, kind):
    a, b = text.strip().lower(), gold.strip().lower()
    if not b:
        return 0.0
    if kind == "exact":
        return float(a == b)
    if kind == "contains":
        return float(b in a)
    if kind == "format":
        return float("问题" in text and "建议" in text and b in a)
    return SequenceMatcher(None, a, b).ratio()


def group_loss(model, tokenizer, x, gold, kind, n):
    # One on-policy GRPO update per group. Reward baseline and old policy are detached.
    model.eval()
    with torch.no_grad():
        ids = model.generate(
            x,
            attention_mask=torch.ones_like(x),
            do_sample=True,
            num_return_sequences=n,
            max_new_tokens=32,
            temperature=1.1,
            top_p=0.96,
            pad_token_id=tokenizer.eos_token_id,
        )
    y = ids[:, x.shape[1] :]
    mask = (y.eq(tokenizer.eos_token_id).cumsum(1) - y.eq(tokenizer.eos_token_id).long()) == 0
    texts = tokenizer.batch_decode(y, skip_special_tokens=True)
    rewards = torch.tensor([score(t, gold, kind) for t in texts], device=x.device)
    adv = (rewards - rewards.mean()) / (rewards.std(unbiased=False) + 1e-5)
    logits = model(ids, use_cache=False).logits[:, x.shape[1] - 1 : -1].float()
    logp = logits.gather(2, y[:, :, None]).squeeze(-1) - logits.logsumexp(-1)
    ratio = (logp - logp.detach()).exp()
    objective = torch.minimum(ratio * adv[:, None], ratio.clamp(0.8, 1.2) * adv[:, None])
    return (
        -((objective * mask).sum(1) / mask.sum(1).clamp_min(1)).mean(),
        float(rewards.mean()),
        bool(adv.abs().sum()),
    )


def main():
    torch.set_num_threads(4)
    torch.manual_seed(27)
    folder = Path(sys.argv[1])
    job = json.loads(sys.stdin.readline())
    p = job["params"]
    root = Path(__file__).resolve().parents[1]
    base = Path(p.get("basePath") or root / "var" / "qwen-base")
    training = job["task"] == "train"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if not training and (folder / "config.json").is_file():
        base = folder
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
    full = p.get("method") == "full"
    dtype = (
        torch.bfloat16
        if device == "cuda" and not full and torch.cuda.is_bf16_supported()
        else torch.float32
    )
    model = AutoModelForCausalLM.from_pretrained(
        base, dtype=dtype, use_safetensors=True, local_files_only=True, trust_remote_code=False
    ).to(device)
    limit = p.get("context", 384)

    def prompt(q):
        return tokenizer.apply_chat_template(
            [{"role": "system", "content": job["system"]}, {"role": "user", "content": q}],
            add_generation_prompt=True,
            tokenize=True,
        )[-min(256, limit - 32) :]

    data = job["data"]
    if not training:
        if (folder / "adapter_config.json").is_file():
            model = PeftModel.from_pretrained(model, folder, local_files_only=True)
        model.eval()
        texts = []
        with torch.inference_mode():
            for i, (q, _) in enumerate(data):
                x = torch.tensor([prompt(q)], device=device)
                out = model.generate(
                    x,
                    attention_mask=torch.ones_like(x),
                    max_new_tokens=p.get("tokens", 64),
                    do_sample=False,
                )
                texts.append(tokenizer.decode(out[0, len(x[0]) :], skip_special_tokens=True))
                print(json.dumps({"step": i + 1, "total": len(data), "curve": []}), flush=True)
        print(json.dumps({"texts": texts, "device": device}))
        return
    if not full:
        rank = p["rank"]
        model = get_peft_model(
            model,
            LoraConfig(
                task_type="CAUSAL_LM",
                r=rank,
                lora_alpha=p.get("alpha") or 2 * rank,
                target_modules=["q_proj", "v_proj"],
                lora_dropout=p.get("dropout", 0.05),
            ),
        )
    model.train()
    trained = [v for v in model.parameters() if v.requires_grad]
    optim = torch.optim.AdamW(trained, lr=p["lr"])
    mode = p.get("mode", "sft")
    total = p["epochs"] * len(data)
    curve = []
    group = p.get("batchSize", 1) * p.get("accumulation", 1)
    warmup = int(total * p.get("warmup", 0))
    rewards = []
    effective = 0

    def supervised(q, a):
        if mode == "pretrain":
            ids = tokenizer.encode(q, add_special_tokens=False)[: limit - 1] + [tokenizer.eos_token_id]
            labels = ids
        else:
            x = prompt(q)
            y = tokenizer.encode(a, add_special_tokens=False)[: limit - len(x) - 1] + [
                tokenizer.eos_token_id
            ]
            ids = x + y
            labels = [-100] * len(x) + y
        return model(
            input_ids=torch.tensor([ids], device=device),
            labels=torch.tensor([labels], device=device),
            use_cache=False,
        ).loss

    for step in range(total):
        q, a = data[step % len(data)]
        if mode == "grpo":
            loss, mean, changed = group_loss(
                model,
                tokenizer,
                torch.tensor([prompt(q)], device=device),
                a,
                p.get("reward", "similar"),
                p.get("groupSize", 4),
            )
            rewards.append(round(mean, 5))
            effective += int(changed)
        else:
            loss = supervised(q, a)
            effective += 1
        (loss / min(group, total - (step // group) * group)).backward()
        if (step + 1) % group == 0 or step + 1 == total:
            torch.nn.utils.clip_grad_norm_(trained, 1.0, error_if_nonfinite=True)
            optim.param_groups[0]["lr"] = p["lr"] * min(1, (step + 1) / max(1, warmup))
            optim.step()
            optim.zero_grad(set_to_none=True)
        curve.append(round(mean if mode == "grpo" else loss.item(), 6))
        print(json.dumps({"step": step + 1, "total": total, "curve": curve[-60:]}), flush=True)
        if p.get("saveEvery") and (step + 1) % p["saveEvery"] == 0 and not full:
            model.save_pretrained(folder / "checkpoint", safe_serialization=True)
    if not effective:
        raise ValueError("no reward variance")
    count = sum(v.numel() for v in trained)
    if p.get("method") == "merge":
        model = model.merge_and_unload()
    model.save_pretrained(folder, safe_serialization=True)
    if full or p.get("method") == "merge":
        tokenizer.save_pretrained(folder)
    validation = p.get("validationRows", [])
    report = {}
    if validation and mode != "grpo":
        model.eval()
        with torch.no_grad():
            report["validationLoss"] = round(
                sum(supervised(q, a).item() for q, a in validation) / len(validation), 6
            )
    print(
        json.dumps(
            {
                "curve": curve[-60:],
                "parameters": count,
                "effective": effective,
                "device": device,
                **report,
            }
        )
    )


if __name__ == "__main__":
    main()
