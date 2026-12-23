import { use, init } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { TooltipComponent, GridComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([LineChart, TooltipComponent, GridComponent, CanvasRenderer])
export function draw(node: HTMLElement, values: number[], name: string, ticks?: string[]) {
  const chart = init(node)
  chart.setOption({
    tooltip: { trigger: 'axis', renderMode: 'richText' },
    grid: { left: 60, right: 18, top: 20, bottom: 30 },
    xAxis: { type: 'category', data: ticks || values.map((_, i) => i + 1) },
    yAxis: { type: 'value' },
    series: [
      {
        name,
        data: values,
        type: 'line',
        smooth: false,
        color: '#6255f5',
        areaStyle: { opacity: 0.09 },
      },
    ],
  })
  const observer = new ResizeObserver(() => chart.resize())
  observer.observe(node)
  return () => {
    observer.disconnect()
    chart.dispose()
  }
}
