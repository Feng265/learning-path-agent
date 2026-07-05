<script setup>
import * as echarts from "echarts";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

const props = defineProps({
  insights: {
    type: Object,
    default: () => ({}),
  },
  skillRadar: {
    type: Object,
    default: () => ({}),
  },
});

const feedbackChartRef = ref(null);
const radarChartRef = ref(null);
let feedbackChart = null;
let radarChart = null;

const feedbackValues = computed(() => [
  props.insights?.feedback_counts?.["容易"] || 0,
  props.insights?.feedback_counts?.["适中"] || 0,
  props.insights?.feedback_counts?.["困难"] || 0,
]);

const radarLabels = computed(() => (props.skillRadar?.dimensions || []).map((item) => item.label));
const radarValues = computed(() => (props.skillRadar?.dimensions || []).map((item) => item.score || 0));

function renderFeedbackChart() {
  if (!feedbackChartRef.value) return;
  if (!feedbackChart) {
    feedbackChart = echarts.init(feedbackChartRef.value);
  }

  feedbackChart.setOption({
    animation: false,
    grid: { top: 12, right: 8, bottom: 8, left: 8, containLabel: true },
    xAxis: {
      type: "category",
      data: ["容易", "适中", "困难"],
      axisLine: { lineStyle: { color: "#E5E7EB" } },
      axisTick: { show: false },
      axisLabel: { color: "#6B7280", fontSize: 12 },
    },
    yAxis: {
      type: "value",
      splitLine: { lineStyle: { color: "#EEF2F7" } },
      axisLabel: { color: "#9CA3AF", fontSize: 11 },
    },
    series: [
      {
        type: "bar",
        data: feedbackValues.value,
        barWidth: 24,
        itemStyle: {
          borderRadius: [8, 8, 0, 0],
          color: ({ dataIndex }) => ["#10A37F", "#94A3B8", "#3B82F6"][dataIndex],
        },
      },
    ],
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
  });
}

function renderRadarChart() {
  if (!radarChartRef.value || !radarLabels.value.length) return;
  if (!radarChart) {
    radarChart = echarts.init(radarChartRef.value);
  }

  radarChart.setOption({
    animation: false,
    radar: {
      center: ["50%", "56%"],
      radius: "64%",
      splitNumber: 4,
      axisName: { color: "#6B7280", fontSize: 11 },
      splitLine: { lineStyle: { color: "#E5E7EB" } },
      splitArea: { areaStyle: { color: ["#FFFFFF", "#F9FAFB"] } },
      axisLine: { lineStyle: { color: "#E5E7EB" } },
      indicator: radarLabels.value.map((name) => ({ name, max: 100 })),
    },
    series: [
      {
        type: "radar",
        data: [
          {
            value: radarValues.value,
            areaStyle: { color: "rgba(16, 163, 127, 0.12)" },
            lineStyle: { color: "#10A37F", width: 1.5 },
            itemStyle: { color: "#10A37F" },
            symbolSize: 5,
          },
        ],
      },
    ],
    tooltip: { trigger: "item" },
  });
}

function resizeCharts() {
  feedbackChart?.resize();
  radarChart?.resize();
}

onMounted(() => {
  renderFeedbackChart();
  renderRadarChart();
  window.addEventListener("resize", resizeCharts);
});

watch([feedbackValues, radarValues], () => {
  renderFeedbackChart();
  renderRadarChart();
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", resizeCharts);
  feedbackChart?.dispose();
  radarChart?.dispose();
});
</script>

<template>
  <div class="chart-grid">
    <section class="chart-card">
      <div class="chart-head">
        <h3>反馈分布</h3>
        <span>最近学习节奏</span>
      </div>
      <div ref="feedbackChartRef" class="chart-canvas"></div>
    </section>

    <section class="chart-card">
      <div class="chart-head">
        <h3>技能轮廓</h3>
        <span>当前能力结构</span>
      </div>
      <div ref="radarChartRef" class="chart-canvas"></div>
    </section>
  </div>
</template>
