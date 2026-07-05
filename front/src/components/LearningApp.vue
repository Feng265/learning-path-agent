<script setup>
import {
  AlertTriangle,
  BookOpen,
  Bot,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Database,
  FileText,
  FileUp,
  LayoutDashboard,
  Loader2,
  LogIn,
  LogOut,
  MessageSquareText,
  PencilLine,
  Radar,
  RefreshCcw,
  Send,
  Sparkles,
  Target,
  TrendingUp,
  UserPlus,
} from "lucide-vue-next";
import { onMounted } from "vue";
import { useLearningApp } from "../composables/useLearningApp";
import InsightCharts from "./InsightCharts.vue";
import SelfIntroPanel from "./SelfIntroPanel.vue";

// 页面组件只负责组织布局和绑定交互。
const app = useLearningApp();

// 页面挂载后优先恢复登录态。
onMounted(app.bootstrap);
</script>

<template>
  <main v-if="!app.isAuthenticated" class="onboarding auth-screen">
    <section class="onboarding-panel auth-panel">
      <div class="brand-row">
        <div class="brand-mark">
          <Sparkles :size="22" />
        </div>
        <div class="auth-title-block">
          <p class="eyebrow">Learning Path Architect</p>
          <h1>{{ app.authTitle }}</h1>
        </div>
      </div>

      <form class="profile-form" @submit.prevent="app.submitAuth">
        <div class="auth-switch" :class="app.authMode" role="tablist" aria-label="账号操作">
          <button
            type="button"
            class="auth-switch-slider"
            :class="app.authMode"
            tabindex="-1"
            aria-hidden="true"
          ></button>
          <button
            type="button"
            class="auth-switch-option"
            :class="{ active: app.authMode === 'login' }"
            @click="app.switchAuthMode('login')"
          >
            <LogIn :size="16" />
            登录
          </button>
          <button
            type="button"
            class="auth-switch-option"
            :class="{ active: app.authMode === 'register' }"
            @click="app.switchAuthMode('register')"
          >
            <UserPlus :size="16" />
            注册
          </button>
        </div>

        <label>
          <span>{{ app.authMode === "login" ? "用户名" : "注册用户名" }}</span>
          <input
            v-model.trim="app.authForm.username"
            autocomplete="username"
            placeholder="至少 3 个字符"
          />
        </label>

        <label>
          <span>密码</span>
          <input
            v-model="app.authForm.password"
            type="password"
            autocomplete="current-password"
            placeholder="至少 6 个字符"
          />
        </label>

        <p v-if="app.notice" class="status-banner">{{ app.notice }}</p>
        <p v-if="app.error" class="error-text">{{ app.error }}</p>

        <button class="primary-button" type="submit" :disabled="app.busy">
          <Loader2
            v-if="app.isAction('login') || app.isAction('register') || app.isAction('auth:restore')"
            class="spin"
            :size="18"
          />
          <LogIn v-else-if="app.authMode === 'login'" :size="18" />
          <UserPlus v-else :size="18" />
          {{ app.busy ? "处理中..." : app.authTitle }}
        </button>
      </form>
    </section>
  </main>

  <main v-else-if="!app.hasProfile" class="onboarding">
    <section class="onboarding-panel">
      <div class="brand-row">
        <div class="brand-mark">
          <Sparkles :size="22" />
        </div>
        <div>
          <p class="eyebrow">Learning Path Architect</p>
          <h1>创建你的学习工作台</h1>
        </div>
        <button class="icon-text-button slim" type="button" @click="app.logout">
          <LogOut :size="16" />
          退出
        </button>
      </div>

      <form class="profile-form" @submit.prevent="app.createProfile">
        <label>
          <span>学习目标</span>
          <textarea v-model="app.profileForm.goal" rows="3" />
        </label>

        <label>
          <span>当前基础</span>
          <textarea v-model="app.profileForm.foundation" rows="3" />
        </label>

        <label>
          <span>可用学习时间</span>
          <input v-model="app.profileForm.available_time" />
        </label>

        <p v-if="app.notice" class="status-banner">{{ app.notice }}</p>
        <p v-if="app.error" class="error-text">{{ app.error }}</p>

        <button class="primary-button" type="submit" :disabled="app.busy">
          <Loader2 v-if="app.isAction('profile')" class="spin" :size="18" />
          <Sparkles v-else :size="18" />
          {{ app.isAction("profile") ? "生成中..." : "生成学习路径" }}
        </button>
      </form>
    </section>
  </main>

  <div v-else class="app-shell dashboard-shell">
    <aside class="sidebar dashboard-sidebar">
      <div class="sidebar-head">
        <div class="brand-row compact">
          <div class="brand-mark">
            <Sparkles :size="18" />
          </div>
          <div>
            <p class="eyebrow">Learning Path</p>
            <h2>Architect</h2>
          </div>
        </div>
      </div>

      <section class="sidebar-profile-card">
        <div class="sidebar-profile-top">
          <div class="avatar-badge">{{ app.userInitial }}</div>
          <div>
            <strong>{{ app.usernameLabel }}</strong>
            <p>{{ app.trackName }}</p>
          </div>
        </div>
        <div class="sidebar-progress-copy">
          <div class="mini-progress-label">
            <span>本周推进</span>
            <strong>{{ app.weeklyProgressPercent }}%</strong>
          </div>
          <div class="score-progress" aria-hidden="true">
            <div
              class="score-progress-fill"
              :style="{ width: `${app.weeklyProgressPercent}%` }"
            ></div>
          </div>
        </div>
      </section>

      <nav class="sidebar-nav" aria-label="主导航">
        <button
          v-for="item in app.navigationItems"
          :key="item.id"
          type="button"
          class="sidebar-nav-item"
          :class="{ active: app.activeNav === item.id }"
          @click="app.jumpToSection(item.id)"
        >
          <span>{{ item.label }}</span>
          <strong>{{ item.badge }}</strong>
        </button>
      </nav>

      <section class="sidebar-card">
        <div class="block-title with-action">
          <span>
            <Target :size="15" />
            学习画像
          </span>
          <button class="text-button" type="button" :disabled="app.busy" @click="app.openProfileEditor">
            <PencilLine :size="14" />
            修改
          </button>
        </div>

        <template v-if="app.isEditingProfile">
          <div class="compact-form">
            <label>
              <span>学习目标</span>
              <textarea v-model="app.profileForm.goal" rows="3" />
            </label>
            <label>
              <span>当前基础</span>
              <textarea v-model="app.profileForm.foundation" rows="3" />
            </label>
            <label>
              <span>可用学习时间</span>
              <input v-model="app.profileForm.available_time" />
            </label>
            <p v-if="app.panelMessages.profile.notice" class="inline-banner">
              {{ app.panelMessages.profile.notice }}
            </p>
            <p v-if="app.panelMessages.profile.error" class="inline-banner error">
              {{ app.panelMessages.profile.error }}
            </p>
            <div class="inline-actions">
              <button class="primary-button" type="button" :disabled="app.busy" @click="app.createProfile">
                <Loader2 v-if="app.isAction('profile')" class="spin" :size="16" />
                <Sparkles v-else :size="16" />
                {{ app.isAction("profile") ? "保存中..." : "保存画像" }}
              </button>
              <button class="secondary-button" type="button" :disabled="app.busy" @click="app.cancelProfileEditor">
                取消
              </button>
            </div>
          </div>
        </template>

        <template v-else>
          <p class="profile-goal">{{ app.state.profile.goal || "尚未设置学习目标" }}</p>
          <div class="meta-line">
            <Clock3 :size="14" />
            {{ app.state.profile.available_time || "未填写学习时间" }}
          </div>
        </template>
      </section>

      <section class="sidebar-card sidebar-meta-card">
        <div class="sidebar-meta-row">
          <CalendarDays :size="16" />
          <span>当前周次</span>
          <strong>第 {{ app.state.week_number || 1 }} 周</strong>
        </div>
        <div class="sidebar-meta-row">
          <CheckCircle2 :size="16" />
          <span>学习反馈</span>
          <strong>{{ app.feedbackCount }} 次</strong>
        </div>
        <div class="sidebar-meta-row">
          <RefreshCcw :size="16" />
          <span>复习循环</span>
          <strong>已关闭</strong>
        </div>
      </section>

      <section class="sidebar-card sidebar-data-card">
        <span class="block-title">
          <Database :size="15" />
          数据存储
        </span>
        <strong>{{ app.databaseLabel }}</strong>
        <small>学习事件会写入数据库，用于生成洞察、卡点和岗位匹配分析。</small>
      </section>

      <div class="sidebar-actions">
        <button class="secondary-button full" :disabled="app.busy" @click="app.createNextWeek">
          <Loader2 v-if="app.isAction('week')" class="spin" :size="16" />
          <ChevronRight v-else :size="16" />
          {{ app.isAction("week") ? "生成中..." : "生成下一周" }}
        </button>
        <button class="secondary-button full" type="button" @click="app.logout">
          <LogOut :size="16" />
          退出登录
        </button>
      </div>
    </aside>

    <main class="workspace dashboard-workspace">
      <header class="topbar dashboard-topbar">
        <div>
          <p class="eyebrow">Source / {{ app.sourceLabel }}</p>
          <h1>学习路径动态控制台</h1>
        </div>

        <div class="topbar-actions">
          <button class="icon-text-button" :disabled="app.busy" @click="app.loadState(true)">
            <Loader2 v-if="app.isAction('refresh')" class="spin" :size="17" />
            <RefreshCcw v-else :size="17" />
            {{ app.isAction("refresh") ? "刷新中..." : "刷新" }}
          </button>
        </div>
      </header>

      <section class="kpi-grid">
        <article v-for="item in app.kpiCards" :key="item.key" class="kpi-card">
          <p>{{ item.label }}</p>
          <strong>{{ item.value }}</strong>
          <span>{{ item.trend }}</span>
          <small>{{ item.helper }}</small>
        </article>
      </section>

      <div class="workspace-flow dashboard-grid">
        <section id="learning" class="panel dashboard-panel hero-panel">
          <div class="panel-heading">
            <div>
              <p class="panel-kicker">Learning Path</p>
              <h2>本周学习路径</h2>
            </div>
            <LayoutDashboard :size="20" />
          </div>

          <div class="hero-grid">
            <article class="hero-focus-card">
              <p class="hero-card-kicker">今日任务</p>
              <template v-if="app.todayPlan">
                <h3>Day {{ app.todayPlan.day }} / {{ app.todayPlan.title }}</h3>
                <p class="objective">{{ app.todayPlan.objective }}</p>
                <div class="topic-list">
                  <span v-for="topic in app.todayPlan.topics" :key="topic">{{ topic }}</span>
                </div>
                <div class="exercise-box">
                  <strong>自测练习</strong>
                  <p>{{ app.todayPlan.exercises?.[0] }}</p>
                </div>
                <div class="feedback-row">
                  <button
                    v-for="item in ['容易', '适中', '困难']"
                    :key="item"
                    :disabled="app.busy"
                    @click="app.submitFeedback(item)"
                  >
                    <Loader2 v-if="app.isAction(`feedback:${item}`)" class="spin" :size="15" />
                    {{ app.isAction(`feedback:${item}`) ? "提交中..." : item }}
                  </button>
                </div>
              </template>
              <template v-else>
                <h3>本周任务已完成</h3>
                <p class="muted">可以生成下一周计划，继续推进到下一阶段。</p>
              </template>
            </article>

            <article class="hero-side-card">
              <div class="hero-side-head">
                <div>
                  <p class="hero-card-kicker">最近 7 天打卡</p>
                  <h3>学习热力图</h3>
                </div>
                <CalendarDays :size="18" />
              </div>
              <div class="heatmap-grid" aria-label="最近七天学习情况">
                <div
                  v-for="item in app.recent7DaysHeatmap"
                  :key="item.date"
                  class="heatmap-cell"
                  :class="`level-${item.level}`"
                >
                  <strong>{{ item.label }}</strong>
                  <span>{{ item.shortDate }}</span>
                </div>
              </div>
              <p class="muted">有学习记录的日期会高亮显示，连续性越稳定，面试叙事也更完整。</p>
            </article>
          </div>

          <div class="quick-grid">
            <article class="quick-card">
              <p class="panel-kicker">Focus</p>
              <h3>本周主攻方向</h3>
              <p>{{ app.skillRadar.track?.name || "数据应用开发" }}</p>
            </article>
            <article class="quick-card">
              <p class="panel-kicker">Gaps</p>
              <h3>主要短板</h3>
              <p>{{ app.skillRadar.recommended_focus?.[0] || "先把高频卡点补齐" }}</p>
            </article>
            <article class="quick-card">
              <p class="panel-kicker">Story</p>
              <h3>可讲亮点</h3>
              <p>{{ app.resumeHighlights.headline || "学习型项目交付" }}</p>
            </article>
          </div>
        </section>

        <section class="dashboard-main-column">
          <section class="panel dashboard-panel chat-panel">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Coach</p>
                <h2>AI 学习教练</h2>
              </div>
              <Bot :size="22" />
            </div>

            <div class="message-list">
              <article
                v-for="message in app.messages"
                :key="message.id"
                class="message"
                :class="message.role"
              >
                <p>{{ message.content }}</p>
              </article>
            </div>

            <form class="chat-input" @submit.prevent="app.sendMessage">
              <input
                v-model="app.input"
                placeholder="输入学习卡点、免费课程、时间安排、历史错题或项目表达问题"
              />
              <button
                class="chat-send-button"
                type="submit"
                :disabled="app.busy || !app.input.trim()"
                aria-label="发送"
              >
                <Loader2 v-if="app.isAction('chat')" class="spin" :size="18" />
                <Send v-else :size="18" />
              </button>
            </form>

            <div class="agent-actions">
              <button
                class="secondary-button"
                type="button"
                :disabled="app.busy"
                @click="app.runAgentWeeklyReview"
              >
                <Loader2 v-if="app.isAction('agent-weekly')" class="spin" :size="16" />
                <RefreshCcw v-else :size="16" />
                立即周复盘
              </button>
            </div>

            <div class="agent-memory-box">
              <input v-model="app.agentMemoryForm.topic" placeholder="记忆主题，例如 SQL join" />
              <textarea
                v-model="app.agentMemoryForm.text"
                rows="3"
                placeholder="把学习笔记或错题写在这里，之后可直接问：我以前在这里犯过什么错"
              ></textarea>
              <div class="inline-actions">
                <button
                  class="secondary-button"
                  type="button"
                  :disabled="app.busy"
                  @click="app.saveAgentMemory('note')"
                >
                  <Loader2 v-if="app.isAction('agent-note')" class="spin" :size="16" />
                  保存笔记
                </button>
                <button
                  class="secondary-button"
                  type="button"
                  :disabled="app.busy"
                  @click="app.saveAgentMemory('error')"
                >
                  <Loader2 v-if="app.isAction('agent-error')" class="spin" :size="16" />
                  保存错题
                </button>
              </div>
            </div>

            <p v-if="app.panelMessages.chat.notice" class="inline-banner">
              {{ app.panelMessages.chat.notice }}
            </p>
            <p v-if="app.panelMessages.agent.notice" class="inline-banner">
              {{ app.panelMessages.agent.notice }}
            </p>
            <p v-if="app.panelMessages.chat.error" class="inline-banner error">
              {{ app.panelMessages.chat.error }}
            </p>
            <p v-if="app.panelMessages.agent.error" class="inline-banner error">
              {{ app.panelMessages.agent.error }}
            </p>
          </section>

          <section class="panel dashboard-panel">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Weekly Plan</p>
                <h2>第 {{ app.state.plan?.week || 1 }} 周路径拆解</h2>
              </div>
              <BookOpen :size="20" />
            </div>

            <div class="day-grid">
              <article
                v-for="day in app.state.plan?.days || []"
                :key="day.day"
                class="day-card"
                :class="{ done: day.completed }"
              >
                <div class="day-card-header">
                  <span>Day {{ day.day }}</span>
                  <CheckCircle2 v-if="day.completed" :size="18" />
                  <CalendarDays v-else :size="18" />
                </div>
                <h3>{{ day.title }}</h3>
                <ul>
                  <li v-for="topic in day.topics.slice(0, 4)" :key="topic">{{ topic }}</li>
                </ul>
                <div class="resource-row">
                  <a
                    v-for="resource in (day.resources || []).slice(0, 2)"
                    :key="resource.url"
                    :href="resource.url"
                    target="_blank"
                    rel="noreferrer"
                  >
                    {{ resource.name }}
                  </a>
                </div>
                <p v-if="day.adjustment_note" class="adjustment">{{ day.adjustment_note }}</p>
              </article>
            </div>
          </section>

          <section id="resume" class="panel dashboard-panel">
            <div class="panel-heading resume-heading">
              <div class="resume-title-block">
                <p class="panel-kicker">Resume Kit</p>
                <h2>怎么制造简历亮点</h2>
                <p class="muted resume-description">
                  先上传简历或项目文档，AI 会分析哪些证据值得放大，再整理成可投递、可复述的表达。
                </p>
              </div>
              <FileText :size="21" />
            </div>

            <div class="resume-upload-box">
              <div class="resume-upload-meta">
                <p>
                  {{
                    app.resumeAdviceForm.file_name ||
                    "支持 .txt / .md / .docx / .pdf，建议直接上传简历正文或项目说明。"
                  }}
                </p>
                <button
                  class="primary-button resume-analyze-button"
                  type="button"
                  :disabled="app.busy || !app.hasResumeAdviceFile"
                  @click="app.analyzeResumeDocument"
                >
                  <Loader2 v-if="app.isAction('resume-advice')" class="spin" :size="18" />
                  <Sparkles v-else :size="18" />
                  {{ app.isAction("resume-advice") ? "分析中..." : "开始亮点分析" }}
                </button>
              </div>
              <label class="resume-upload-trigger" aria-label="上传文档">
                <input
                  class="sr-only-file"
                  type="file"
                  accept=".txt,.md,.docx,.pdf,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf"
                  @change="app.selectResumeDocument"
                />
                <FileUp :size="18" />
              </label>
            </div>

            <p v-if="app.panelMessages.resumeAdvice.notice" class="inline-banner">
              {{ app.panelMessages.resumeAdvice.notice }}
            </p>
            <p v-if="app.panelMessages.resumeAdvice.error" class="inline-banner error">
              {{ app.panelMessages.resumeAdvice.error }}
            </p>

            <p v-if="app.error && !app.panelMessages.resumeAdvice.error" class="inline-banner error">
              {{ app.error }}
            </p>

            <div v-if="app.resumeAdviceResult" class="resume-advice-result">
              <div class="resume-advice-actions">
                <p class="radar-track">{{ app.resumeAdviceResult.headline || "亮点放大建议" }}</p>
                <button
                  class="secondary-button"
                  :class="{ copied: app.copiedAction === 'resume-highlights' }"
                  type="button"
                  @click="app.copyResumeHighlights"
                >
                  {{
                    app.copiedAction === "resume-highlights"
                      ? "已复制简历亮点"
                      : "复制简历亮点"
                  }}
                </button>
              </div>

              <p class="muted">{{ app.resumeAdviceResult.summary }}</p>

              <div class="resume-advice-grid">
                <article>
                  <h3>当前可放大</h3>
                  <p v-for="item in app.resumeAdviceResult.current_strengths || []" :key="item">
                    {{ item }}
                  </p>
                </article>
                <article>
                  <h3>缺失信号</h3>
                  <p v-for="item in app.resumeAdviceResult.missing_signals || []" :key="item">
                    {{ item }}
                  </p>
                </article>
              </div>

              <div v-if="app.resumeAdviceResult.rewrite_suggestions?.length" class="focus-list">
                <p v-for="item in app.resumeAdviceResult.rewrite_suggestions" :key="item">
                  {{ item }}
                </p>
              </div>

              <div class="resume-advice-grid">
                <article>
                  <h3>建议补充的项目证据</h3>
                  <p v-for="item in app.resumeAdviceResult.project_evidence_to_add || []" :key="item">
                    {{ item }}
                  </p>
                </article>
                <article>
                  <h3>面试可直接说的亮点</h3>
                  <p v-for="item in app.resumeAdviceResult.interviewable_bullets || []" :key="item">
                    {{ item }}
                  </p>
                </article>
              </div>
            </div>

            <p class="radar-track">{{ app.resumeHighlights.headline || "学习型项目交付" }}</p>

            <div class="resume-bullets">
              <p v-for="item in app.resumeHighlights.bullets || []" :key="item">{{ item }}</p>
            </div>

            <div class="resume-projects">
              <article
                v-for="project in app.resumeHighlights.projects || []"
                :key="project.title"
                class="resume-project-card"
              >
                <h3>{{ project.title }}</h3>
                <p>{{ project.summary }}</p>
                <div class="resume-tags">
                  <span v-for="keyword in project.keywords || []" :key="keyword">{{ keyword }}</span>
                </div>
              </article>
            </div>

            <div v-if="app.resumeHighlights.keywords?.length" class="resume-keywords">
              <span v-for="keyword in app.resumeHighlights.keywords" :key="keyword">{{ keyword }}</span>
            </div>

            <div v-if="app.resumeHighlights.next_up?.length" class="focus-list">
              <p v-for="item in app.resumeHighlights.next_up" :key="item">{{ item }}</p>
            </div>
          </section>

          <section id="stuck" class="panel dashboard-panel compact-panel">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Stuck Points</p>
                <h2>卡点库</h2>
              </div>
              <AlertTriangle :size="21" />
            </div>

            <div
              class="stuck-board"
              :class="{
                'single-column': !app.masteredStuckPoints.length || !app.pendingStuckPoints.length,
              }"
            >
              <div class="stuck-column">
                <div class="stuck-column-head">
                  <h3>待复盘</h3>
                  <span>{{ app.pendingStuckPoints.length }}</span>
                </div>

                <div v-if="app.pendingStuckPoints.length" class="stuck-list">
                  <article v-for="point in app.pendingStuckPoints" :key="point.id" class="stuck-card">
                    <div>
                      <span class="stuck-status pending">待复盘</span>
                      <h3>{{ point.topic }}</h3>
                      <p>{{ point.source_title || "来自困难反馈" }}</p>
                    </div>

                    <div class="stuck-meta">
                      <span>困难 {{ point.hard_count }} 次</span>
                      <span>最近 {{ point.last_seen_date }}</span>
                    </div>

                    <button
                      class="secondary-button full"
                      type="button"
                      :disabled="app.busy"
                      @click="app.markStuckPointMastered(point.id)"
                    >
                      <BookOpen :size="16" />
                      标记掌握
                    </button>
                  </article>
                </div>

                <p v-else class="muted">当前没有待复盘卡点。</p>
              </div>

              <div class="stuck-column">
                <div class="stuck-column-head">
                  <h3>已掌握</h3>
                  <span>{{ app.masteredStuckPoints.length }}</span>
                </div>

                <div v-if="app.masteredStuckPoints.length" class="stuck-list">
                  <article
                    v-for="point in app.masteredStuckPoints"
                    :key="`mastered-${point.id}`"
                    class="stuck-card resolved"
                  >
                    <div>
                      <span class="stuck-status mastered">已掌握</span>
                      <h3>{{ point.topic }}</h3>
                      <p>{{ point.source_title || "已完成闭环" }}</p>
                    </div>

                    <div class="stuck-meta">
                      <span>困难 {{ point.hard_count }} 次</span>
                      <span>最近 {{ point.last_seen_date }}</span>
                    </div>

                    <button
                      v-if="app.masteredPointIds.includes(String(point.id))"
                      class="secondary-button full"
                      type="button"
                      :disabled="app.busy"
                      @click="app.undoStuckPointMastered(point.id)"
                    >
                      <RefreshCcw :size="16" />
                      移回待复盘
                    </button>
                  </article>
                </div>

                <p v-else class="muted">还没有移动到“已掌握”区域的卡点。</p>
              </div>
            </div>
          </section>

          <SelfIntroPanel
            :intro="app.selfIntro"
            :copied="app.copiedAction === 'self-intro'"
            :on-copy="app.copySelfIntro"
          />

          <section id="interview" class="panel dashboard-panel interview-dashboard">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Mock Interview</p>
                <h2>面试训练看板</h2>
              </div>
              <MessageSquareText :size="20" />
            </div>

            <div class="interview-dashboard-grid">
              <section class="sub-panel">
                <div class="sub-panel-head">
                  <div>
                    <p class="panel-kicker">Mock Questions</p>
                    <h3>模拟面试题</h3>
                  </div>
                  <button class="text-button" type="button" @click="app.rotateInterviewPanel('mockInterview')">
                    <RefreshCcw :size="15" />
                    换一组
                  </button>
                </div>
                <p class="muted">{{ app.mockInterview.summary || "系统会根据你的学习状态动态生成面试练习题。" }}</p>
                <div class="interview-list">
                  <article v-for="item in app.visibleMockQuestions" :key="item.question" class="interview-card">
                    <div class="card-row">
                      <h3>{{ item.question }}</h3>
                      <span class="difficulty-pill medium">适中</span>
                    </div>
                    <p class="interview-why">{{ item.why_asked }}</p>
                    <div class="interview-points">
                      <span v-for="point in item.talking_points || []" :key="point">{{ point }}</span>
                    </div>
                    <p class="interview-task">{{ item.practice_task }}</p>
                  </article>
                </div>
              </section>

              <section class="sub-panel">
                <div class="sub-panel-head">
                  <div>
                    <p class="panel-kicker">Story Bank</p>
                    <h3>{{ app.interviewStoryPack.headline || "STAR 面试故事库" }}</h3>
                  </div>
                  <button class="text-button" type="button" @click="app.rotateInterviewPanel('storyBank')">
                    <RefreshCcw :size="15" />
                    换一组
                  </button>
                </div>
                <p class="story-tip">
                  {{ app.interviewStoryPack.usage_tip || "先讲场景，再讲 Task / Action / Result。" }}
                </p>
                <div class="story-list">
                  <article v-for="story in app.visibleStoryCards" :key="story.id" class="story-card">
                    <div class="story-card-head">
                      <h3>{{ story.title }}</h3>
                      <span>{{ story.question_hint }}</span>
                    </div>
                    <div class="story-points">
                      <p><strong>S</strong>{{ story.situation }}</p>
                      <p><strong>T</strong>{{ story.task }}</p>
                      <p><strong>A</strong>{{ story.action }}</p>
                      <p><strong>R</strong>{{ story.result }}</p>
                    </div>
                    <div class="story-metrics">
                      <span v-for="metric in story.metrics || []" :key="metric">{{ metric }}</span>
                    </div>
                    <p class="story-signal">{{ story.interviewer_signal }}</p>
                    <button
                      class="secondary-button full"
                      :class="{ copied: app.copiedStoryId === story.id }"
                      type="button"
                      @click="app.copyInterviewStory(story.id, story.answer || '')"
                    >
                      {{ app.copiedStoryId === story.id ? "已复制口述版" : "复制口述版" }}
                    </button>
                  </article>
                </div>
              </section>

              <section class="sub-panel">
                <div class="sub-panel-head">
                  <div>
                    <p class="panel-kicker">Follow Up</p>
                    <h3>{{ app.followUpPack.headline || "面试官追问训练" }}</h3>
                  </div>
                  <button class="text-button" type="button" @click="app.rotateInterviewPanel('followUp')">
                    <RefreshCcw :size="15" />
                    换一组
                  </button>
                </div>
                <p class="muted">{{ app.followUpPack.summary || "训练你把第一层回答继续讲深。" }}</p>
                <div class="followup-list">
                  <article
                    v-for="item in app.visibleFollowUps"
                    :key="`${item.story_id}-${item.question}`"
                    class="followup-card"
                  >
                    <div class="card-row">
                      <h3>{{ item.title }}</h3>
                      <span class="difficulty-pill hard">追问</span>
                    </div>
                    <p class="followup-question">{{ item.question }}</p>
                    <div class="followup-points">
                      <p v-for="point in item.what_to_cover || []" :key="point">{{ point }}</p>
                    </div>
                    <p class="followup-trap">追问陷阱：{{ item.trap }}</p>
                  </article>
                </div>
              </section>
            </div>
          </section>
        </section>

        <aside class="dashboard-side-column">
          <section class="panel dashboard-panel compact-panel insights-panel-block">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Insights</p>
                <h2>学习洞察</h2>
              </div>
              <TrendingUp :size="21" />
            </div>

            <div class="insight-metrics compact-grid">
              <div>
                <span>完成天数</span>
                <strong>{{ app.insights.total_completed_days || 0 }}</strong>
              </div>
              <div>
                <span>活跃日期</span>
                <strong>{{ app.insights.active_days || 0 }}</strong>
              </div>
            </div>

            <div class="feedback-bars compact-grid" aria-label="反馈分布">
              <div v-for="item in ['容易', '适中', '困难']" :key="item">
                <span>{{ item }}</span>
                <strong>{{ app.insights.feedback_counts?.[item] || 0 }}</strong>
              </div>
            </div>

            <div v-if="app.insights.weak_topics?.length" class="weak-topic-list">
              <span v-for="item in app.insights.weak_topics" :key="item.topic">
                {{ item.topic }} / {{ item.hard_count }}
              </span>
            </div>

            <p class="muted">{{ app.insights.suggestion }}</p>
            <InsightCharts :insights="app.insights" :skill-radar="app.skillRadar" />
          </section>

          <section class="panel dashboard-panel compact-panel">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Next Up</p>
                <h2>下一步行动</h2>
              </div>
              <Sparkles :size="21" />
            </div>
            <div class="focus-list">
              <p v-for="item in app.resumeHighlights.next_up || []" :key="item">{{ item }}</p>
            </div>
          </section>

          <section id="job-match" class="panel dashboard-panel compact-panel job-match-panel-block">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Job Match</p>
                <h2>岗位 JD 分析</h2>
              </div>
              <Target :size="21" />
            </div>

            <label class="jd-input">
              <span>粘贴岗位 JD</span>
              <textarea
                v-model="app.jobMatchForm.job_description"
                rows="5"
                placeholder="例如：负责 Python 数据处理、SQL 分析、仪表盘开发..."
              />
            </label>

            <button class="primary-button" type="button" :disabled="app.busy" @click="app.analyzeJobMatch">
              <Loader2 v-if="app.isAction('job-match')" class="spin" :size="18" />
              <Target v-else :size="18" />
              {{ app.isAction("job-match") ? "分析中..." : "开始匹配分析" }}
            </button>

            <p v-if="app.panelMessages.jobMatch.notice" class="inline-banner">
              {{ app.panelMessages.jobMatch.notice }}
            </p>
            <p v-if="app.panelMessages.jobMatch.error" class="inline-banner error">
              {{ app.panelMessages.jobMatch.error }}
            </p>

            <div v-if="app.jobMatchResult" class="jd-result">
              <div class="jd-score">
                <strong>{{ app.jobMatchResult.match_score || 0 }}</strong>
                <span>匹配度</span>
              </div>
              <div class="score-progress" aria-hidden="true">
                <div
                  class="score-progress-fill blue"
                  :style="{ width: `${app.jobMatchResult.match_score || 0}%` }"
                ></div>
              </div>

              <p class="radar-track">{{ app.jobMatchResult.job_title_hint || "目标岗位" }}</p>
              <p class="muted">{{ app.jobMatchResult.summary }}</p>

              <div class="jd-grid">
                <article>
                  <h3>已覆盖</h3>
                  <p v-for="item in app.jobMatchResult.matched_skills || []" :key="item.skill">
                    {{ item.skill }} - {{ item.evidence }}
                  </p>
                </article>
                <article>
                  <h3>待补齐</h3>
                  <p v-for="item in app.jobMatchResult.missing_skills || []" :key="item.skill">
                    {{ item.skill }} - {{ item.action }}
                  </p>
                </article>
              </div>

              <div v-if="app.jobMatchResult.next_steps?.length" class="focus-list">
                <p v-for="item in app.jobMatchResult.next_steps" :key="item">{{ item }}</p>
              </div>
            </div>
          </section>

          <section class="panel dashboard-panel compact-panel radar-panel-block">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Career Radar</p>
                <h2>职业技能雷达</h2>
              </div>
              <Radar :size="21" />
            </div>

            <p class="radar-track">{{ app.skillRadar.track?.name || "通用数字化交付" }}</p>
            <p class="muted">
              {{ app.skillRadar.track?.reason || "系统会根据你的目标自动生成岗位导向分析。" }}
            </p>

            <div class="radar-score">
              <strong>{{ app.skillRadar.readiness_score || 0 }}</strong>
              <span>岗位匹配度</span>
            </div>
            <div class="score-progress" aria-hidden="true">
              <div
                class="score-progress-fill"
                :style="{ width: `${app.skillRadar.readiness_score || 0}%` }"
              ></div>
            </div>

            <div class="signal-row">
              <span v-for="signal in app.skillRadar.market_signals || []" :key="signal">{{ signal }}</span>
            </div>

            <div class="radar-list">
              <article
                v-for="item in app.skillRadar.dimensions || []"
                :key="item.key"
                class="radar-item"
                :class="item.status"
              >
                <div>
                  <span>{{ item.label }}</span>
                  <strong>{{ item.score }}</strong>
                </div>
                <div class="score-progress compact" aria-hidden="true">
                  <div class="score-progress-fill" :style="{ width: `${item.score || 0}%` }"></div>
                </div>
                <p>{{ item.reason }}</p>
              </article>
            </div>

            <div v-if="app.skillRadar.recommended_focus?.length" class="focus-list">
              <p v-for="item in app.skillRadar.recommended_focus" :key="item">{{ item }}</p>
            </div>
          </section>

          <section class="panel dashboard-panel compact-panel">
            <div class="panel-heading">
              <div>
                <p class="panel-kicker">Signals</p>
                <h2>面试信号</h2>
              </div>
              <BookOpen :size="21" />
            </div>
            <div class="signal-row">
              <span v-for="signal in app.skillRadar.market_signals || []" :key="signal">{{ signal }}</span>
            </div>
          </section>
        </aside>
      </div>
    </main>
  </div>
</template>
