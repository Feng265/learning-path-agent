<script setup>
// 这个组件专门负责展示“面试自我介绍”。
// 它只接收已经整理好的文案，不关心数据如何计算，从而保持职责单一。
defineProps({
  intro: {
    type: String,
    default: "",
  },
  copied: {
    type: Boolean,
    default: false,
  },
  onCopy: {
    type: Function,
    default: null,
  },
});
</script>

<template>
  <section class="panel intro-panel">
    <div class="panel-heading intro-heading">
      <div class="intro-copy-block">
        <p class="panel-kicker">Self Intro</p>
        <h2>面试自我介绍</h2>
        <p class="radar-track">60 秒版本</p>
      </div>
      <button class="secondary-button" :class="{ copied }" type="button" @click="onCopy?.()">
        {{ copied ? "已复制自我介绍" : "复制自我介绍" }}
      </button>
    </div>
    <div class="intro-body">
      <p class="intro-copy">
        {{ intro || "先做一次岗位 JD 分析，系统会结合当前学习证据生成一段自我介绍。" }}
      </p>
      <p class="muted intro-helper">
        先讲目标方向，再讲项目证据，最后补一句下一阶段准备，表达会更自然。
      </p>
    </div>
  </section>
</template>
