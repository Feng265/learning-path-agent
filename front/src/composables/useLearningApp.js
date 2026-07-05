import { computed, reactive, ref } from "vue";

// 统一管理前端状态、接口调用和页面交互。
// 页面层只负责展示，避免把业务逻辑再次堆回组件模板。
export function useLearningApp() {
  // 默认请求本地 FastAPI 服务；部署时可通过环境变量覆盖。
  const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
  // 登录 token 保存在浏览器本地，用于刷新后恢复会话。
  const TOKEN_STORAGE_KEY = "learning_path_auth_token";
  // 纯前端记录“已掌握卡点”，满足仪表盘上的本地移动交互。
  const MASTERED_POINTS_STORAGE_KEY = "learning_path_mastered_points";
  // 记录最近几次 JD 匹配分数，用于顶部 KPI 展示“匹配度变化”。
  const JOB_MATCH_HISTORY_STORAGE_KEY = "learning_path_job_match_history";

  // `state` 保存后端返回的完整学习状态快照。
  const state = ref(null);
  // `busy` 用于统一禁用按钮，避免重复提交。
  const busy = ref(false);
  // `activeAction` 让页面知道当前是哪个动作在执行。
  const activeAction = ref("");
  // 顶层错误提示。
  const error = ref("");
  // 顶层状态提示。
  const notice = ref("");
  // AI 学习教练输入框内容。
  const input = ref("");
  const agentInput = ref("");
  // 最近一次复制成功的故事卡 id。
  const copiedStoryId = ref("");
  // 最近一次复制成功的固定动作，例如“简历亮点”或“自我介绍”。
  const copiedAction = ref("");
  // 登录 token 从本地恢复。
  const authToken = ref(localStorage.getItem(TOKEN_STORAGE_KEY) || "");
  // 当前登录用户名。
  const currentUser = ref("");
  // 登录或注册模式。
  const authMode = ref("login");
  // 当前高亮的侧边导航项。
  const activeNav = ref("learning");
  // 纯前端“已掌握卡点”列表。
  const masteredPointIds = ref([]);
  // JD 匹配历史分数。
  const jobMatchHistory = ref([]);

  // 登录表单。
  const authForm = reactive({
    username: "",
    password: "",
  });

  // 学习画像表单，保留一组默认示例值方便首次体验。
  const profileForm = reactive({
    goal: "我想在两个月内做出一个 Agent 项目，并能在面试里讲清楚实现思路。",
    foundation: "会一点 Python 和 pandas，但后端、工程化和项目交付经验偏少。",
    available_time: "工作日每天 1 小时，周末每天 3 小时。",
  });

  // JD 分析输入。
  const jobMatchForm = reactive({
    job_description: "",
  });
  // 最近一次 JD 分析结果。
  const jobMatchResult = ref(null);

  // 简历亮点分析上传表单。
  const resumeAdviceForm = reactive({
    file_name: "",
    mime_type: "",
    content_base64: "",
    size: 0,
  });
  // 最近一次“制造简历亮点”的分析结果。
  const resumeAdviceResult = ref(null);
  const agentMessages = ref([
    {
      id: crypto.randomUUID(),
      role: "assistant",
      content:
        "我是新的自主 Agent。你可以让我找真实课程、读取日历空闲时间、检索历史错题，或立即做周复盘。",
      source: "langgraph_agent",
    },
  ]);
  const agentMemoryForm = reactive({
    topic: "",
    text: "",
  });
  // 当前是否处于学习画像编辑态。
  const isEditingProfile = ref(false);

  // 模块内消息，避免所有反馈都堆到页面最顶层。
  const panelMessages = reactive({
    chat: { error: "", notice: "" },
    agent: { error: "", notice: "" },
    jobMatch: { error: "", notice: "" },
    resumeAdvice: { error: "", notice: "" },
    profile: { error: "", notice: "" },
  });

  // 面试训练模块支持在前端本地轮换候选内容。
  const interviewRotation = reactive({
    mockInterview: 0,
    storyBank: 0,
    followUp: 0,
  });

  // 对话区默认放一条欢迎消息。
  const messages = ref([
    {
      id: crypto.randomUUID(),
      role: "assistant",
      content: "我会结合你的学习目标、反馈、复习记录和岗位要求，持续调整学习路径与面试准备重点。",
    },
  ]);

  // 统一解析本地 JSON 字符串，避免 localStorage 异常导致页面报错。
  function parseStoredList(rawValue) {
    if (!rawValue) return [];
    try {
      const value = JSON.parse(rawValue);
      return Array.isArray(value) ? value : [];
    } catch {
      return [];
    }
  }

  // 给不同用户生成独立的本地缓存 key，避免多个账号串数据。
  function userScopedStorageKey(baseKey) {
    return currentUser.value ? `${baseKey}:${currentUser.value}` : baseKey;
  }

  // 恢复“已掌握卡点”的前端本地状态。
  function loadMasteredPointIds() {
    masteredPointIds.value = parseStoredList(
      localStorage.getItem(userScopedStorageKey(MASTERED_POINTS_STORAGE_KEY)),
    )
      .map((item) => String(item))
      .filter(Boolean);
  }

  // 保存“已掌握卡点”的前端本地状态。
  function persistMasteredPointIds() {
    if (!currentUser.value) return;
    localStorage.setItem(
      userScopedStorageKey(MASTERED_POINTS_STORAGE_KEY),
      JSON.stringify(masteredPointIds.value),
    );
  }

  // 恢复 JD 匹配历史，用于 KPI 趋势展示。
  function loadJobMatchHistory() {
    jobMatchHistory.value = parseStoredList(
      localStorage.getItem(userScopedStorageKey(JOB_MATCH_HISTORY_STORAGE_KEY)),
    )
      .map((item) => Number(item))
      .filter((item) => Number.isFinite(item));
  }

  // 保存 JD 匹配历史。
  function persistJobMatchHistory() {
    if (!currentUser.value) return;
    localStorage.setItem(
      userScopedStorageKey(JOB_MATCH_HISTORY_STORAGE_KEY),
      JSON.stringify(jobMatchHistory.value.slice(-8)),
    );
  }

  // 将当前用户的本地交互缓存一次性恢复。
  function hydrateLocalCaches() {
    loadMasteredPointIds();
    loadJobMatchHistory();
  }

  // 追加一次 JD 匹配记录，供顶部 KPI 计算变化值。
  function appendJobMatchHistory(score) {
    const numericScore = Number(score);
    if (!Number.isFinite(numericScore)) return;
    jobMatchHistory.value = [...jobMatchHistory.value.slice(-7), numericScore];
    persistJobMatchHistory();
  }

  // 登录态由 token 和用户名共同决定。
  const isAuthenticated = computed(() => Boolean(authToken.value && currentUser.value));
  // 是否已经创建学习画像。
  const hasProfile = computed(() => Boolean(state.value?.has_profile));
  // 当前计划来源标签。
  const sourceLabel = computed(() => state.value?.source || "local");
  // 反馈次数。
  const feedbackCount = computed(() => state.value?.feedback_history?.length || 0);
  // 未完成复习数。
  const reviewCount = computed(
    () => state.value?.review_schedule?.filter((item) => !item.completed).length || 0,
  );
  // 登录页标题。
  const authTitle = computed(() => (authMode.value === "login" ? "登录账号" : "注册账号"));
  // 学习洞察数据。
  const insights = computed(() => state.value?.insights || {});
  // 原始卡点数据。
  const stuckPoints = computed(() => state.value?.stuck_points || []);
  // 技能雷达数据。
  const skillRadar = computed(
    () => state.value?.skill_radar || { dimensions: [], market_signals: [], recommended_focus: [] },
  );
  // 模拟面试题数据。
  const mockInterview = computed(
    () => state.value?.mock_interview || { role_title: "", summary: "", questions: [] },
  );
  // 简历亮点数据。
  const resumeHighlights = computed(
    () =>
      state.value?.resume_highlights || {
        headline: "",
        bullets: [],
        projects: [],
        keywords: [],
        next_up: [],
      },
  );
  // STAR 故事库数据。
  const interviewStoryPack = computed(
    () =>
      state.value?.interview_story_pack || {
        headline: "",
        summary: "",
        usage_tip: "",
        stories: [],
      },
  );
  // 面试官追问训练数据。
  const followUpPack = computed(
    () =>
      state.value?.follow_up_pack || {
        headline: "",
        summary: "",
        follow_ups: [],
      },
  );
  // 数据库驱动展示。
  const databaseLabel = computed(() =>
    state.value?.database_driver === "mysql" ? "MySQL / PyMySQL" : "SQLite",
  );
  // 当前是否已经选择了文档文件。
  const hasResumeAdviceFile = computed(() => Boolean(resumeAdviceForm.content_base64));
  // 当前周计划天数。
  const planDays = computed(() => state.value?.plan?.days || []);
  // 今日计划。
  const todayPlan = computed(() => state.value?.today_plan || null);
  // 最近的复习任务。
  const reviewTasks = computed(() => state.value?.review_tasks || []);
  // 当前职业方向名称。
  const trackName = computed(() => skillRadar.value?.track?.name || "成长中方向");
  // 当前用户昵称。
  const usernameLabel = computed(() => currentUser.value || "未登录用户");
  // 头像首字。
  const userInitial = computed(() => (currentUser.value?.slice(0, 1) || "A").toUpperCase());
  // 阅读准备度。
  const readinessScore = computed(() => Number(skillRadar.value?.readiness_score || 0));
  // 最新匹配分数，优先显示 JD 分析结果，没有就回落到技能雷达分数。
  const latestMatchScore = computed(() =>
    Number(jobMatchResult.value?.match_score ?? readinessScore.value ?? 0),
  );
  // 当前周已完成天数。
  const completedPlanDays = computed(
    () => planDays.value.filter((day) => Boolean(day.completed)).length,
  );
  // 当前周计划完成率。
  const weeklyProgressPercent = computed(() => {
    if (!planDays.value.length) return 0;
    return Math.round((completedPlanDays.value / planDays.value.length) * 100);
  });
  // 匹配度变化，来自最近两次 JD 分析结果。
  const matchScoreDelta = computed(() => {
    if (jobMatchHistory.value.length < 2) return 0;
    const last = jobMatchHistory.value[jobMatchHistory.value.length - 1];
    const previous = jobMatchHistory.value[jobMatchHistory.value.length - 2];
    return last - previous;
  });

  // 生成最近 7 天热力图数据。
  const recent7DaysHeatmap = computed(() => {
    const events = state.value?.feedback_history || [];
    const activityMap = new Map();

    events.forEach((item) => {
      const date = String(item.date || "");
      if (!date) return;
      activityMap.set(date, (activityMap.get(date) || 0) + 1);
    });

    const weekdayFormatter = new Intl.DateTimeFormat("zh-CN", { weekday: "short" });
    const dayFormatter = new Intl.DateTimeFormat("zh-CN", {
      month: "numeric",
      day: "numeric",
    });

    return Array.from({ length: 7 }, (_, index) => {
      const currentDate = new Date();
      currentDate.setHours(0, 0, 0, 0);
      currentDate.setDate(currentDate.getDate() - (6 - index));
      const isoDate = currentDate.toISOString().slice(0, 10);
      const count = activityMap.get(isoDate) || 0;

      return {
        date: isoDate,
        label: weekdayFormatter.format(currentDate),
        shortDate: dayFormatter.format(currentDate),
        count,
        completed: count > 0,
        level: Math.min(count, 3),
      };
    });
  });

  // 统计最近 7 天内有学习记录的天数。
  const weeklyStudyDays = computed(
    () => recent7DaysHeatmap.value.filter((item) => item.completed).length,
  );

  // 原始卡点分成“待复盘”和“已掌握”两个前端区域。
  const pendingStuckPoints = computed(() =>
    stuckPoints.value.filter(
      (item) => item.status !== "resolved" && !masteredPointIds.value.includes(String(item.id)),
    ),
  );

  // 已掌握区域同时接纳后端已解决卡点和前端本地标记掌握的卡点。
  const masteredStuckPoints = computed(() =>
    stuckPoints.value.filter(
      (item) => item.status === "resolved" || masteredPointIds.value.includes(String(item.id)),
    ),
  );

  // 顶部 KPI 数据。
  const kpiCards = computed(() => [
    {
      key: "study-days",
      label: "本周学习天数",
      value: `${weeklyStudyDays.value}/7`,
      helper: "最近七天内有学习记录的日期数",
      trend: weeklyStudyDays.value >= 5 ? "状态稳定" : "继续保持节奏",
    },
    {
      key: "stuck-resolved",
      label: "解决卡点数",
      value: String(masteredStuckPoints.value.length),
      helper: "已移入“已掌握”区域的卡点数量",
      trend:
        masteredStuckPoints.value.length > 0
          ? `较好，待复盘 ${pendingStuckPoints.value.length} 个`
          : "先处理高频卡点",
    },
    {
      key: "match-delta",
      label: "匹配度变化",
      value: `${latestMatchScore.value}%`,
      helper: "相较于上一次 JD 分析的变化",
      trend:
        matchScoreDelta.value === 0
          ? "暂无变化"
          : `${matchScoreDelta.value > 0 ? "+" : ""}${matchScoreDelta.value}%`,
    },
  ]);

  // 侧边导航。
  const navigationItems = computed(() => [
    { id: "learning", label: "学习路径", badge: `${weeklyProgressPercent.value}%` },
    { id: "interview", label: "面试训练", badge: String(visibleMockQuestions.value.length) },
    { id: "resume", label: "简历亮点", badge: String(resumeHighlights.value.bullets?.length || 0) },
    { id: "job-match", label: "岗位匹配", badge: `${latestMatchScore.value}%` },
    { id: "stuck", label: "卡点库", badge: String(pendingStuckPoints.value.length) },
  ]);

  // 三个面试模块的轮换展示列表。
  const visibleMockQuestions = computed(() => {
    const pack = mockInterview.value;
    const pool = pack.question_pool?.length ? pack.question_pool : pack.questions || [];
    if (!pool.length) return [];
    const size = Math.min(3, pool.length);
    const start = interviewRotation.mockInterview % pool.length;
    return Array.from({ length: size }, (_, index) => pool[(start + index) % pool.length]);
  });

  const visibleStoryCards = computed(() => {
    const pack = interviewStoryPack.value;
    const pool = pack.story_pool?.length ? pack.story_pool : pack.stories || [];
    if (!pool.length) return [];
    const size = Math.min(3, pool.length);
    const start = interviewRotation.storyBank % pool.length;
    return Array.from({ length: size }, (_, index) => pool[(start + index) % pool.length]);
  });

  const visibleFollowUps = computed(() => {
    const pack = followUpPack.value;
    const pool = pack.follow_up_pool?.length ? pack.follow_up_pool : pack.follow_ups || [];
    if (!pool.length) return [];
    const size = Math.min(4, pool.length);
    const start = interviewRotation.followUp % pool.length;
    return Array.from({ length: size }, (_, index) => pool[(start + index) % pool.length]);
  });

  // 将学习证据压缩成一段可直接使用的自我介绍。
  const selfIntro = computed(() => {
    const goal = state.value?.profile?.goal?.trim();
    const headline = resumeHighlights.value?.headline || "学习型项目交付";
    const matched = jobMatchResult.value?.matched_skills?.[0]?.skill;
    const gap = jobMatchResult.value?.missing_skills?.[0]?.skill;

    return [
      `我目前主要围绕 ${trackName.value} 方向做学习和项目训练，目标是 ${goal || "持续提升工程化和表达能力"}。`,
      `最近我在整理 ${headline}，把学习内容转成可演示、可复盘、可面试表达的成果。`,
      matched ? `从岗位要求看，我已经覆盖了 ${matched} 等能力。` : "",
      gap ? `下一步我会优先补强 ${gap}。` : "",
    ]
      .filter(Boolean)
      .join(" ");
  });

  // 将简历亮点整理成一段可直接复制粘贴的文本。
  const resumeCopyText = computed(() => {
    const sections = [];

    if (resumeAdviceResult.value) {
      const advice = resumeAdviceResult.value;
      sections.push("简历可用亮点");

      const bullets = [
        ...(advice.interviewable_bullets || []),
        ...(advice.current_strengths || []),
      ]
        .filter(Boolean)
        .slice(0, 6);

      sections.push(...bullets.map((item) => `- ${item}`));

      if (advice.project_evidence_to_add?.length) {
        sections.push("\n后续补充证据");
        sections.push(...advice.project_evidence_to_add.slice(0, 3).map((item) => `- ${item}`));
      }

      return sections.join("\n").trim();
    }

    if (resumeHighlights.value?.headline) {
      sections.push(resumeHighlights.value.headline);
    }

    if (resumeHighlights.value?.bullets?.length) {
      sections.push(...resumeHighlights.value.bullets.map((item) => `- ${item}`));
    }

    if (resumeHighlights.value?.projects?.length) {
      sections.push(
        ...resumeHighlights.value.projects.map((project) => {
          const keywords = project.keywords?.length
            ? `（关键词：${project.keywords.join(" / ")}）`
            : "";
          return `- ${project.title}：${project.summary}${keywords}`;
        }),
      );
    }

    if (resumeHighlights.value?.keywords?.length) {
      sections.push(`关键词：${resumeHighlights.value.keywords.join(" / ")}`);
    }

    return sections.join("\n").trim();
  });

  // 判断某个按钮是否正在执行中。
  function isAction(action) {
    return activeAction.value === action;
  }

  // 清空所有模块内提示。
  function clearPanelMessages() {
    Object.values(panelMessages).forEach((item) => {
      item.error = "";
      item.notice = "";
    });
  }

  // 给指定模块写入提示文案。
  function setPanelMessage(panel, type, message) {
    if (!panelMessages[panel]) return;
    panelMessages[panel][type] = message;
    if (type === "error") {
      panelMessages[panel].notice = "";
    }
    if (type === "notice") {
      panelMessages[panel].error = "";
    }
  }

  // 进入请求态时统一设置 busy、notice 和 error。
  function startAction(action, message) {
    activeAction.value = action;
    busy.value = true;
    error.value = "";
    notice.value = message;
  }

  // 请求成功后统一结束 busy。
  function finishAction(message) {
    notice.value = message;
    activeAction.value = "";
    busy.value = false;
  }

  // 请求失败后统一结束 busy 并展示错误。
  function failAction(err, fallback = "操作失败，请稍后重试。") {
    error.value = err?.message || fallback;
    notice.value = fallback;
    activeAction.value = "";
    busy.value = false;
  }

  // 设置“已复制”反馈，并在短时间后恢复默认文案。
  function markCopiedAction(target, message) {
    copiedAction.value = target;
    notice.value = message;
    setTimeout(() => {
      if (copiedAction.value === target) {
        copiedAction.value = "";
      }
    }, 1800);
  }

  // 将接口的 detail 对象压平成人类可读的中文错误信息。
  function normalizeApiErrorDetail(detail) {
    const fieldLabels = {
      body: "请求体",
      username: "用户名",
      password: "密码",
      job_description: "岗位 JD",
      file_name: "文档名称",
      mime_type: "文档类型",
      content_base64: "文档内容",
    };

    if (!detail) return "";
    if (typeof detail === "string") return detail;

    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (typeof item === "string") return item;
          const loc = Array.isArray(item?.loc)
            ? item.loc.map((part) => fieldLabels[part] || String(part)).join(" / ")
            : "";
          const message = item?.msg || item?.message || "输入内容不符合要求。";
          return loc ? `${loc}：${message}` : message;
        })
        .join("；");
    }

    if (typeof detail === "object") {
      if (typeof detail.message === "string") {
        return detail.message;
      }

      return Object.entries(detail)
        .map(([key, value]) => {
          const label = fieldLabels[key] || key;
          const normalizedValue =
            typeof value === "object" ? normalizeApiErrorDetail(value) : String(value);
          return `${label}：${normalizedValue}`;
        })
        .join("；");
    }

    return String(detail);
  }

  // 统一发送请求，并自动附带 token。
  async function request(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (!headers["Content-Type"] && !headers["content-type"]) {
      headers["Content-Type"] = "application/json";
    }
    if (authToken.value) {
      headers.Authorization = `Bearer ${authToken.value}`;
    }

    const response = await fetch(`${API_BASE}${path}`, {
      headers,
      ...options,
    });
    const payload = await response.json().catch(() => null);

    if (!response.ok) {
      if (response.status === 401 && authToken.value && !path.startsWith("/api/auth/")) {
        logout(false);
      }
      throw new Error(
        normalizeApiErrorDetail(payload?.detail) ||
          normalizeApiErrorDetail(payload?.message) ||
          "请求失败",
      );
    }

    return payload;
  }

  // 登录或注册成功后统一写入 token、state 和本地缓存。
  function applyAuthPayload(payload) {
    authToken.value = payload.data.token;
    currentUser.value = payload.data.username;
    state.value = payload.data.state;
    jobMatchResult.value = null;
    resumeAdviceResult.value = null;
    resetResumeAdviceForm();
    localStorage.setItem(TOKEN_STORAGE_KEY, authToken.value);
    hydrateLocalCaches();
  }

  // 前端先做一层登录表单校验。
  function validateAuthForm(username, password) {
    if (!username) return "请输入用户名。";
    if (username.length < 3) return "用户名至少需要 3 个字符，请重新输入。";
    if (!password) return "请输入密码。";
    if (password.length < 6) return "密码至少需要 6 个字符，请重新输入。";
    return "";
  }

  // JD 至少需要足够长，前端先拦截，避免直接打到后端变成 422。
  function validateJobDescription(jobDescription) {
    if (!jobDescription) return "请先粘贴岗位 JD 内容。";
    if (jobDescription.length < 20) return "岗位 JD 至少需要 20 个字符，请补充后再分析。";
    return "";
  }

  // 学习画像字段需要满足后端最小长度要求，前端先拦截 422。
  function validateProfileForm(goal, foundation, availableTime) {
    if (!goal) return "请输入学习目标。";
    if (goal.length < 2) return "学习目标至少需要 2 个字符。";
    if (!foundation) return "请输入当前基础。";
    if (foundation.length < 2) return "当前基础至少需要 2 个字符。";
    if (!availableTime) return "请输入可用学习时间。";
    if (availableTime.length < 2) return "可用学习时间至少需要 2 个字符。";
    return "";
  }

  // 重置文档上传信息。
  function resetResumeAdviceForm() {
    resumeAdviceForm.file_name = "";
    resumeAdviceForm.mime_type = "";
    resumeAdviceForm.content_base64 = "";
    resumeAdviceForm.size = 0;
  }

  // 上传文件前先做类型和大小校验。
  function validateResumeDocument(file) {
    if (!file) return "请先选择一个文档文件。";

    const isAllowedType = /\.(txt|md|docx|pdf)$/i.test(file.name);
    if (!isAllowedType) return "目前只支持 .txt、.md、.docx、.pdf 文档。";
    if (file.size < 80) return "文档内容过少，请上传更完整的简历或项目描述。";
    if (file.size > 2 * 1024 * 1024) return "文档不能超过 2MB，请精简后再上传。";

    return "";
  }

  // 浏览器把文件转成 base64 后再提交给后端。
  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = typeof reader.result === "string" ? reader.result : "";
        const [, base64 = ""] = result.split(",", 2);
        resolve(base64);
      };
      reader.onerror = () => reject(new Error("文档读取失败。"));
      reader.readAsDataURL(file);
    });
  }

  // 将当前 state 里的学习画像同步到可编辑表单。
  function syncProfileFormFromState() {
    profileForm.goal = state.value?.profile?.goal || "";
    profileForm.foundation = state.value?.profile?.foundation || "";
    profileForm.available_time = state.value?.profile?.available_time || "";
  }

  // 进入学习画像编辑态。
  function openProfileEditor() {
    syncProfileFormFromState();
    isEditingProfile.value = true;
    setPanelMessage("profile", "notice", "");
    setPanelMessage("profile", "error", "");
  }

  // 取消学习画像编辑态。
  function cancelProfileEditor() {
    syncProfileFormFromState();
    isEditingProfile.value = false;
    setPanelMessage("profile", "notice", "已取消修改。");
  }

  // 前端切换面试训练模块的候选内容。
  function rotateInterviewPanel(panel) {
    if (panel === "mockInterview") {
      interviewRotation.mockInterview += 1;
      return;
    }
    if (panel === "storyBank") {
      interviewRotation.storyBank += 1;
      return;
    }
    if (panel === "followUp") {
      interviewRotation.followUp += 1;
    }
  }

  // 点击侧边导航时滚动到对应区域。
  function jumpToSection(sectionId) {
    activeNav.value = sectionId;
    const section = document.getElementById(sectionId);
    section?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // 纯前端标记卡点掌握，并移动到“已掌握”区域。
  function markStuckPointMastered(pointId) {
    const normalizedId = String(pointId);
    if (masteredPointIds.value.includes(normalizedId)) return;
    masteredPointIds.value = [...masteredPointIds.value, normalizedId];
    persistMasteredPointIds();
    notice.value = "该卡点已移入“已掌握”区域。";
  }

  // 允许把本地掌握状态撤回，方便继续复盘。
  function undoStuckPointMastered(pointId) {
    const normalizedId = String(pointId);
    masteredPointIds.value = masteredPointIds.value.filter((item) => item !== normalizedId);
    persistMasteredPointIds();
    notice.value = "已移回待复盘区域。";
  }

  // 提交登录或注册。
  async function submitAuth() {
    const username = authForm.username.trim();
    const password = authForm.password;

    const validationMessage = validateAuthForm(username, password);
    if (validationMessage) {
      error.value = validationMessage;
      notice.value = validationMessage;
      return;
    }

    const action = authMode.value === "login" ? "login" : "register";
    startAction(action, authMode.value === "login" ? "正在登录..." : "正在注册...");

    try {
      const payload = await request(`/api/auth/${action}`, {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      applyAuthPayload(payload);
      authForm.password = "";
      finishAction(payload.message);
    } catch (err) {
      failAction(err, authMode.value === "login" ? "登录失败。" : "注册失败。");
    }
  }

  // 切换登录或注册模式时清空提示。
  function switchAuthMode(mode) {
    authMode.value = mode;
    error.value = "";
    notice.value = "";
    clearPanelMessages();
  }

  // 退出登录并清空当前会话状态。
  function logout(showNotice = true) {
    authToken.value = "";
    currentUser.value = "";
    state.value = null;
    jobMatchResult.value = null;
    resumeAdviceResult.value = null;
    copiedStoryId.value = "";
    copiedAction.value = "";
    isEditingProfile.value = false;
    masteredPointIds.value = [];
    jobMatchHistory.value = [];
    activeNav.value = "learning";
    resetResumeAdviceForm();
    clearPanelMessages();
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    if (showNotice) {
      notice.value = "已退出登录。";
    }
  }

  // 页面刷新后尝试恢复登录状态。
  async function bootstrap() {
    if (!authToken.value) return;

    startAction("auth:restore", "正在恢复登录状态...");
    try {
      const payload = await request("/api/auth/me");
      currentUser.value = payload.data.username;
      state.value = payload.data.state;
      syncProfileFormFromState();
      hydrateLocalCaches();
      finishAction(payload.message);
    } catch (err) {
      logout(false);
      failAction(err, "登录已过期，请重新登录。");
    }
  }

  // 拉取最新状态快照。
  async function loadState(showFeedback = false) {
    if (showFeedback) startAction("refresh", "正在刷新最新学习状态...");

    try {
      const payload = await request("/api/state");
      state.value = payload.data;
      syncProfileFormFromState();
      error.value = "";
      if (showFeedback) finishAction("刷新完成，数据已更新。");
    } catch (err) {
      if (showFeedback) {
        failAction(err, "刷新失败，请确认后端服务是否正在运行。");
      } else {
        error.value = err.message;
      }
    }
  }

  // 创建学习画像并生成首周计划。
  async function createProfile() {
    const goal = profileForm.goal.trim();
    const foundation = profileForm.foundation.trim();
    const availableTime = profileForm.available_time.trim();
    const validationMessage = validateProfileForm(goal, foundation, availableTime);

    if (validationMessage) {
      error.value = validationMessage;
      notice.value = validationMessage;
      setPanelMessage("profile", "error", validationMessage);
      return;
    }

    startAction("profile", "正在生成学习路径...");
    setPanelMessage("profile", "error", "");

    try {
      const payload = await request("/api/profile", {
        method: "POST",
        body: JSON.stringify({
          goal,
          foundation,
          available_time: availableTime,
        }),
      });
      state.value = payload.data;
      syncProfileFormFromState();
      isEditingProfile.value = false;
      messages.value.push({
        id: crypto.randomUUID(),
        role: "assistant",
        content: payload.message,
        source: payload.data?.source,
      });
      setPanelMessage("profile", "notice", payload.message || "学习画像已更新。");
      finishAction(payload.message || "学习路径生成完成。");
    } catch (err) {
      setPanelMessage("profile", "error", err?.message || "学习路径生成失败。");
      failAction(err, "学习路径生成失败。");
    }
  }

  // 提交学习难度反馈，并触发后端动态调整计划。
  async function submitFeedback(feedback) {
    startAction(`feedback:${feedback}`, `正在提交反馈：${feedback}...`);

    try {
      const payload = await request("/api/feedback", {
        method: "POST",
        body: JSON.stringify({ feedback }),
      });
      state.value = payload.data;
      messages.value.push(
        { id: crypto.randomUUID(), role: "user", content: `今日反馈：${feedback}` },
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: payload.message,
          source: payload.data?.source,
        },
      );
      finishAction(payload.message || "反馈已记录，计划已更新。");
    } catch (err) {
      failAction(err, "反馈提交失败。");
    }
  }

  // 基于当前进展生成下一周计划。
  async function createNextWeek() {
    startAction("week", "正在生成下一周计划...");

    try {
      const payload = await request("/api/week/new", {
        method: "POST",
        body: JSON.stringify({}),
      });
      state.value = payload.data;
      messages.value.push({
        id: crypto.randomUUID(),
        role: "assistant",
        content: payload.message,
        source: payload.data?.source,
      });
      finishAction(payload.message || "下一周计划已生成。");
    } catch (err) {
      failAction(err, "生成下一周失败。");
    }
  }

  // 批量标记当前到期的复习任务完成。
  async function completeReviews() {
    startAction("reviews", "正在标记复习任务...");

    try {
      const payload = await request("/api/reviews/complete", { method: "POST" });
      state.value = payload.data;
      finishAction(payload.message || "复习任务已标记完成。");
    } catch (err) {
      failAction(err, "标记复习失败。");
    }
  }

  // 保留后端卡点状态接口，供其他场景继续使用。
  async function resolveStuckPoint(pointId) {
    startAction(`stuck:${pointId}`, "正在更新卡点状态...");

    try {
      const payload = await request(`/api/stuck-points/${pointId}/resolve`, { method: "POST" });
      state.value = payload.data;
      finishAction(payload.message || "卡点已更新。");
    } catch (err) {
      failAction(err, "卡点更新失败。");
    }
  }

  // 向教练发送一条对话消息。
  function updateMessageContent(messageId, content) {
    const index = messages.value.findIndex((item) => item.id === messageId);
    if (index === -1) return;
    messages.value[index] = { ...messages.value[index], content };
  }

  function streamAssistantText(messageId, text) {
    const fullText = String(text || "");
    updateMessageContent(messageId, "");
    if (!fullText) return Promise.resolve();

    return new Promise((resolve) => {
      let index = 0;
      let visibleText = "";
      const step = () => {
        const nextIndex = Math.min(index + 2, fullText.length);
        visibleText += fullText.slice(index, nextIndex);
        updateMessageContent(messageId, visibleText);
        index = nextIndex;
        if (index >= fullText.length) {
          resolve();
          return;
        }
        window.setTimeout(step, 22);
      };
      step();
    });
  }

  async function sendMessage() {
    const content = input.value.trim();
    if (!content) return;

    input.value = "";
    setPanelMessage("chat", "error", "");
    setPanelMessage("chat", "notice", "");
    messages.value.push({ id: crypto.randomUUID(), role: "user", content });
    const assistantMessage = {
      id: crypto.randomUUID(),
      role: "assistant",
      content: "正在思考...",
    };
    messages.value.push(assistantMessage);
    startAction("chat", "正在生成教练回复...");

    try {
      const payload = await request("/api/chat", {
        method: "POST",
        body: JSON.stringify({ message: content }),
      });
      await streamAssistantText(assistantMessage.id, payload.data.answer);
      setPanelMessage("chat", "notice", "教练回复已生成。");
      finishAction("教练回复已生成。");
    } catch (err) {
      updateMessageContent(assistantMessage.id, err.message);
      setPanelMessage("chat", "error", err?.message || "教练回复生成失败。");
      failAction(err, "教练回复生成失败。");
    }
  }

  // 分析 JD 与当前学习状态的匹配度。
  async function sendAgentMessage() {
    const content = agentInput.value.trim();
    if (!content) return;

    agentInput.value = "";
    setPanelMessage("agent", "error", "");
    setPanelMessage("agent", "notice", "");
    agentMessages.value.push({ id: crypto.randomUUID(), role: "user", content });
    startAction("agent-chat", "自主 Agent 正在规划、执行和反思...");

    try {
      const payload = await request("/api/agent/chat", {
        method: "POST",
        body: JSON.stringify({ message: content }),
      });
      messages.value.push({
        id: crypto.randomUUID(),
        role: "assistant",
        content: payload.data.answer,
        source: payload.data.source,
      });
      setPanelMessage("agent", "notice", payload.message || "自主 Agent 已完成。");
      finishAction(payload.message || "自主 Agent 已完成。");
    } catch (err) {
      messages.value.push({
        id: crypto.randomUUID(),
        role: "assistant",
        content: err?.message || "自主 Agent 执行失败。",
      });
      setPanelMessage("agent", "error", err?.message || "自主 Agent 执行失败。");
      failAction(err, "自主 Agent 执行失败。");
    }
  }

  async function runAgentWeeklyReview() {
    setPanelMessage("agent", "error", "");
    startAction("agent-weekly", "自主 Agent 正在执行周复盘...");

    try {
      const payload = await request("/api/agent/weekly-review", { method: "POST" });
      messages.value.push({
        id: crypto.randomUUID(),
        role: "assistant",
        content: payload.data.answer,
        source: payload.data.source,
      });
      setPanelMessage("agent", "notice", payload.message || "周复盘已完成。");
      finishAction(payload.message || "周复盘已完成。");
    } catch (err) {
      setPanelMessage("agent", "error", err?.message || "周复盘失败。");
      failAction(err, "周复盘失败。");
    }
  }

  async function saveAgentMemory(kind = "note") {
    const topic = agentMemoryForm.topic.trim();
    const text = agentMemoryForm.text.trim();
    if (!topic || !text) {
      setPanelMessage("agent", "error", "请先填写主题和内容。");
      return;
    }

    const action = kind === "error" ? "agent-error" : "agent-note";
    const path = kind === "error" ? "/api/agent/error" : "/api/agent/note";
    startAction(action, kind === "error" ? "正在保存错题/卡点..." : "正在保存学习笔记...");

    try {
      const payload = await request(path, {
        method: "POST",
        body: JSON.stringify({ topic, text }),
      });
      messages.value.push({
        id: crypto.randomUUID(),
        role: "assistant",
        content: `${payload.message} 之后可以问：“我以前在 ${topic} 这里犯过什么错”。`,
        source: payload.data.kind,
      });
      agentMemoryForm.topic = "";
      agentMemoryForm.text = "";
      setPanelMessage("agent", "notice", payload.message);
      finishAction(payload.message);
    } catch (err) {
      setPanelMessage("agent", "error", err?.message || "保存向量记忆失败。");
      failAction(err, "保存向量记忆失败。");
    }
  }

  async function analyzeJobMatch() {
    const jobDescription = jobMatchForm.job_description.trim();
    const validationMessage = validateJobDescription(jobDescription);
    if (validationMessage) {
      jobMatchResult.value = null;
      error.value = validationMessage;
      notice.value = validationMessage;
      setPanelMessage("jobMatch", "error", validationMessage);
      return;
    }

    setPanelMessage("jobMatch", "error", "");
    startAction("job-match", "正在分析岗位 JD 匹配度...");

    try {
      const payload = await request("/api/job-match", {
        method: "POST",
        body: JSON.stringify({ job_description: jobDescription }),
      });
      jobMatchResult.value = payload.data;
      appendJobMatchHistory(payload.data?.match_score);
      setPanelMessage("jobMatch", "notice", payload.message || "岗位 JD 匹配分析完成。");
      finishAction(payload.message || "岗位 JD 匹配分析完成。");
    } catch (err) {
      setPanelMessage("jobMatch", "error", err?.message || "岗位 JD 匹配分析失败。");
      failAction(err, "岗位 JD 匹配分析失败。");
    }
  }

  // 用户选择文档后先在前端完成校验和读取。
  async function selectResumeDocument(event) {
    const file = event?.target?.files?.[0];
    const validationMessage = validateResumeDocument(file);

    if (validationMessage) {
      resetResumeAdviceForm();
      resumeAdviceResult.value = null;
      if (event?.target) {
        event.target.value = "";
      }
      error.value = validationMessage;
      notice.value = validationMessage;
      setPanelMessage("resumeAdvice", "error", validationMessage);
      return;
    }

    try {
      const contentBase64 = await fileToBase64(file);
      resumeAdviceForm.file_name = file.name;
      resumeAdviceForm.mime_type = file.type || "application/octet-stream";
      resumeAdviceForm.content_base64 = contentBase64;
      resumeAdviceForm.size = file.size;
      resumeAdviceResult.value = null;
      error.value = "";
      notice.value = `已选择文档：${file.name}`;
      setPanelMessage("resumeAdvice", "notice", `已选择文档：${file.name}`);
    } catch (err) {
      resetResumeAdviceForm();
      resumeAdviceResult.value = null;
      if (event?.target) {
        event.target.value = "";
      }
      error.value = err?.message || "文档读取失败，请重新选择。";
      setPanelMessage("resumeAdvice", "error", err?.message || "文档读取失败，请重新选择。");
    }
  }

  // 将简历或项目文档交给后端解析，再输出亮点制造建议。
  async function analyzeResumeDocument() {
    if (!resumeAdviceForm.content_base64) {
      error.value = "请先上传 .txt、.md、.docx 或 .pdf 文档。";
      notice.value = "请先上传 .txt、.md、.docx 或 .pdf 文档。";
      setPanelMessage("resumeAdvice", "error", "请先上传 .txt、.md、.docx 或 .pdf 文档。");
      return;
    }

    setPanelMessage("resumeAdvice", "error", "");
    startAction("resume-advice", "正在分析文档并提炼简历亮点...");

    try {
      const payload = await request("/api/resume-highlights/advice", {
        method: "POST",
        body: JSON.stringify({
          file_name: resumeAdviceForm.file_name,
          mime_type: resumeAdviceForm.mime_type,
          content_base64: resumeAdviceForm.content_base64,
        }),
      });
      resumeAdviceResult.value = payload.data;
      setPanelMessage("resumeAdvice", "notice", payload.message || "文档亮点分析完成。");
      finishAction(payload.message || "文档亮点分析完成。");
    } catch (err) {
      setPanelMessage("resumeAdvice", "error", err?.message || "简历亮点分析失败。");
      failAction(err, "简历亮点分析失败。");
    }
  }

  // 复制 STAR 口述版。
  async function copyInterviewStory(storyId, answer) {
    if (!answer?.trim()) {
      error.value = "当前没有可复制的口述内容。";
      return;
    }

    try {
      await navigator.clipboard.writeText(answer);
      copiedStoryId.value = storyId;
      notice.value = "STAR 口述版已复制到剪贴板。";
      setTimeout(() => {
        if (copiedStoryId.value === storyId) {
          copiedStoryId.value = "";
        }
      }, 1800);
    } catch {
      error.value = "复制失败，请检查浏览器剪贴板权限。";
    }
  }

  // 复制简历亮点。
  async function copyResumeHighlights() {
    if (!resumeCopyText.value) {
      error.value = "当前没有可复制的简历亮点内容。";
      return;
    }

    try {
      await navigator.clipboard.writeText(resumeCopyText.value);
      markCopiedAction("resume-highlights", "简历亮点已复制到剪贴板。");
    } catch {
      error.value = "复制失败，请检查浏览器剪贴板权限。";
    }
  }

  // 复制自我介绍。
  async function copySelfIntro() {
    if (!selfIntro.value) {
      error.value = "请先生成岗位 JD 分析，再复制自我介绍。";
      return;
    }

    try {
      await navigator.clipboard.writeText(selfIntro.value);
      markCopiedAction("self-intro", "自我介绍已复制到剪贴板。");
    } catch {
      error.value = "复制失败，请检查浏览器剪贴板权限。";
    }
  }

  // 向页面暴露状态和动作。
  return reactive({
    state,
    busy,
    activeAction,
    error,
    notice,
    input,
    agentInput,
    copiedStoryId,
    copiedAction,
    isEditingProfile,
    panelMessages,
    interviewRotation,
    authToken,
    currentUser,
    authMode,
    activeNav,
    authForm,
    profileForm,
    jobMatchForm,
    jobMatchResult,
    resumeAdviceForm,
    resumeAdviceResult,
    agentMessages,
    agentMemoryForm,
    messages,
    masteredPointIds,
    jobMatchHistory,
    isAuthenticated,
    hasProfile,
    hasResumeAdviceFile,
    sourceLabel,
    feedbackCount,
    reviewCount,
    authTitle,
    insights,
    stuckPoints,
    pendingStuckPoints,
    masteredStuckPoints,
    skillRadar,
    mockInterview,
    resumeHighlights,
    interviewStoryPack,
    followUpPack,
    databaseLabel,
    planDays,
    todayPlan,
    reviewTasks,
    trackName,
    usernameLabel,
    userInitial,
    readinessScore,
    latestMatchScore,
    weeklyProgressPercent,
    recent7DaysHeatmap,
    weeklyStudyDays,
    kpiCards,
    navigationItems,
    selfIntro,
    resumeCopyText,
    visibleMockQuestions,
    visibleStoryCards,
    visibleFollowUps,
    isAction,
    startAction,
    finishAction,
    failAction,
    clearPanelMessages,
    setPanelMessage,
    request,
    applyAuthPayload,
    validateAuthForm,
    validateJobDescription,
    resetResumeAdviceForm,
    validateResumeDocument,
    syncProfileFormFromState,
    openProfileEditor,
    cancelProfileEditor,
    rotateInterviewPanel,
    jumpToSection,
    markStuckPointMastered,
    undoStuckPointMastered,
    selectResumeDocument,
    submitAuth,
    switchAuthMode,
    logout,
    bootstrap,
    loadState,
    createProfile,
    submitFeedback,
    createNextWeek,
    completeReviews,
    resolveStuckPoint,
    sendMessage,
    sendAgentMessage,
    runAgentWeeklyReview,
    saveAgentMemory,
    analyzeJobMatch,
    analyzeResumeDocument,
    copyInterviewStory,
    copyResumeHighlights,
    copySelfIntro,
  });
}
