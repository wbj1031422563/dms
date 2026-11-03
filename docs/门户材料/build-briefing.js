const pptxgen = require("pptxgenjs");

const pres = new pptxgen();
pres.defineLayout({ name: "WIDE", width: 13.333, height: 7.5 });
pres.layout = "WIDE";
pres.author = "研究总院";
pres.title = "研发门户登录与集成汇报";
pres.subject = "泛微、竹云、DMS 现状与后续做法";

const FONT = "Microsoft YaHei";
const GREEN = "12352C";
const GREEN2 = "1B5E45";
const GREEN_DEEP = "0E2A22";
const CREAM = "F4F1EA";
const WHITE = "FFFFFF";
const INK = "1C2421";
const MUTED = "5E6A64";
const COPPER = "A8642E";
const COPPER_SOFT = "C4A27A";
const LEAF = "E6F0EA";
const SAND = "F8F1E6";
const LINE = "E4DDD2";
const TOTAL = 11;

function shade() {
  return { type: "outer", color: "1C2421", blur: 14, offset: 2, angle: 135, opacity: 0.1 };
}

function card(slide, x, y, w, h, fill) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h,
    fill: { color: fill || WHITE },
    rectRadius: 0.1,
    shadow: shade(),
  });
}

function badge(slide, x, y, label, fill, textColor) {
  slide.addShape(pres.shapes.OVAL, {
    x, y, w: 0.46, h: 0.46, fill: { color: fill },
  });
  slide.addText(String(label), {
    x, y: y + 0.06, w: 0.46, h: 0.34,
    fontFace: FONT, fontSize: 14, color: textColor || WHITE, bold: true,
    align: "center", margin: 0,
  });
}

function chrome(slide, kicker, title) {
  slide.background = { color: CREAM };
  slide.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 0.08, h: 7.5, fill: { color: GREEN },
  });
  slide.addShape(pres.shapes.OVAL, {
    x: 0.46, y: 0.3, w: 0.13, h: 0.13, fill: { color: COPPER },
  });
  slide.addText(kicker, {
    x: 0.7, y: 0.22, w: 8, h: 0.28,
    fontFace: FONT, fontSize: 12, color: COPPER, bold: true, margin: 0,
  });
  slide.addText(title, {
    x: 0.44, y: 0.5, w: 12.4, h: 0.5,
    fontFace: FONT, fontSize: 28, color: GREEN, bold: true, margin: 0,
  });
  slide.addShape(pres.shapes.RECTANGLE, {
    x: 0.46, y: 1.1, w: 1.05, h: 0.045, fill: { color: COPPER },
  });
}

function footer(slide, n) {
  slide.addShape(pres.shapes.RECTANGLE, {
    x: 0.46, y: 7.02, w: 12.4, h: 0.012, fill: { color: LINE },
  });
  slide.addText("研究总院研发门户  ·  2026年10月", {
    x: 0.46, y: 7.12, w: 8, h: 0.24,
    fontFace: FONT, fontSize: 11, color: "8A938C", margin: 0,
  });
  slide.addText(String(n).padStart(2, "0") + "   /   " + String(TOTAL).padStart(2, "0"), {
    x: 9.6, y: 7.12, w: 3.25, h: 0.24,
    fontFace: FONT, fontSize: 11, color: "8A938C", align: "right", margin: 0,
  });
}

function hairline(slide, x, y, w) {
  slide.addShape(pres.shapes.RECTANGLE, {
    x, y, w, h: 0.012, fill: { color: LINE },
  });
}

// ---------- 1 封面 ----------
{
  const s = pres.addSlide();
  s.background = { color: GREEN };
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 0.16, h: 7.5, fill: { color: COPPER },
  });
  s.addShape(pres.shapes.OVAL, {
    x: 10.4, y: -1.7, w: 4.6, h: 4.6, fill: { color: GREEN_DEEP },
  });
  s.addShape(pres.shapes.OVAL, {
    x: 11.55, y: 5.55, w: 2.5, h: 2.5, fill: { color: GREEN_DEEP },
  });
  s.addText("研究总院  ·  内部汇报", {
    x: 0.72, y: 0.48, w: 8, h: 0.3,
    fontFace: FONT, fontSize: 14, color: COPPER_SOFT, margin: 0,
  });
  s.addText("研发门户怎么认人、怎么跳转", {
    x: 0.7, y: 1.15, w: 11.6, h: 0.78,
    fontFace: FONT, fontSize: 38, color: WHITE, bold: true, margin: 0,
  });
  s.addText("泛微负责流程和已经接好的老系统。竹云负责认人。\nDMS 做研究总院的入口，后面按这个顺序往下做。", {
    x: 0.72, y: 2.12, w: 10.2, h: 0.78,
    fontFace: FONT, fontSize: 16, color: "D5E4DC", margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0.72, y: 3.12, w: 1.6, h: 0.05, fill: { color: COPPER },
  });

  const roles = [
    ["01", "竹云", "认人", "账号、部门、在职"],
    ["02", "DMS", "入口", "谁能看见、送到哪"],
    ["03", "泛微", "流程", "OA 和已经接好的系统"],
  ];
  roles.forEach((r, i) => {
    const x = 0.72 + i * 4.05;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 4.55, w: 3.85, h: 1.72,
      fill: { color: "1A4636" }, rectRadius: 0.1,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.06, y: 4.72, w: 0.06, h: 1.38, fill: { color: COPPER },
    });
    s.addText(r[0], {
      x: x + 0.28, y: 4.7, w: 1.1, h: 0.28,
      fontFace: FONT, fontSize: 12, color: COPPER_SOFT, bold: true, margin: 0,
    });
    s.addText(r[1] + "  ·  " + r[2], {
      x: x + 0.28, y: 5.02, w: 3.35, h: 0.46,
      fontFace: FONT, fontSize: 22, color: WHITE, bold: true, margin: 0,
    });
    s.addText(r[3], {
      x: x + 0.28, y: 5.56, w: 3.35, h: 0.36,
      fontFace: FONT, fontSize: 13, color: "C9DDD3", margin: 0,
    });
  });
  s.addText("2026年10月     依据《门户材料》五份说明", {
    x: 0.72, y: 6.9, w: 10, h: 0.28,
    fontFace: FONT, fontSize: 12, color: "8FADA1", margin: 0,
  });
  s.addNotes("开场只讲结论：不替换泛微，不替换竹云。门户是研究总院的工作入口。新系统跟 DMS 接竹云；老系统继续走泛微。");
}

// ---------- 2 结论 ----------
{
  const s = pres.addSlide();
  chrome(s, "结论", "三句话定后面的做法");
  const items = [
    ["01", GREEN, "竹云认人", "账号、部门、在职状态以竹云为准。员工从统一身份认证登录。工号用来识别同一个人。"],
    ["02", GREEN2, "门户认入口", "DMS 继续当研究总院的工作台。它负责谁能看见哪个系统，并把浏览器送到下一站。"],
    ["03", COPPER, "泛微认流程和老系统", "请假、公文、合同、报销留在 OA。已经接在泛微上的系统，继续用泛微自己的票。"],
  ];
  items.forEach((it, i) => {
    const y = 1.38 + i * 1.78;
    card(s, 0.46, y, 12.4, 1.64, WHITE);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 0.7, y: y + 0.42, w: 1.05, h: 0.8,
      fill: { color: it[1] }, rectRadius: 0.08,
    });
    s.addText(it[0], {
      x: 0.7, y: y + 0.58, w: 1.05, h: 0.46,
      fontFace: FONT, fontSize: 18, color: WHITE, bold: true, align: "center", margin: 0,
    });
    s.addText(it[2], {
      x: 2.05, y: y + 0.32, w: 10.4, h: 0.42,
      fontFace: FONT, fontSize: 20, color: GREEN, bold: true, margin: 0,
    });
    s.addText(it[3], {
      x: 2.05, y: y + 0.84, w: 10.4, h: 0.48,
      fontFace: FONT, fontSize: 15, color: INK, margin: 0,
    });
  });
  footer(s, 2);
  s.addNotes("如果领导只记一句：新系统跟 DMS 接竹云；OA 和已接泛微的老系统用泛微的票；门户只做入口和跳转。");
}

// ---------- 3 三套系统 ----------
{
  const s = pres.addSlide();
  chrome(s, "逻辑", "三套系统各管一件事");
  const cols = [
    [GREEN, "01", "竹云 IAM", "全集团身份源", ["账号、部门、是否在职", "浏览器里的登录态", "每个新系统单独注册"]],
    [GREEN2, "02", "DMS 门户", "研究总院的入口", ["员工从这里登录", "按场景列出系统", "把人送到 OA 或新系统"]],
    [COPPER, "03", "泛微 OA", "流程和存量系统", ["请假、公文、合同、报销", "给已接入的老系统发票", "不作为新系统的身份源"]],
  ];
  cols.forEach((c, i) => {
    const x = 0.46 + i * 4.22;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.38, w: 4.02, h: 4.42,
      fill: { color: c[0] }, rectRadius: 0.1,
      shadow: shade(),
    });
    s.addText(c[1], {
      x: x + 0.28, y: 1.56, w: 1.4, h: 0.32,
      fontFace: FONT, fontSize: 13, color: "F3E0CC", bold: true, margin: 0,
    });
    s.addText(c[2], {
      x: x + 0.28, y: 1.96, w: 3.45, h: 0.48,
      fontFace: FONT, fontSize: 24, color: WHITE, bold: true, margin: 0,
    });
    s.addText(c[3], {
      x: x + 0.28, y: 2.48, w: 3.45, h: 0.32,
      fontFace: FONT, fontSize: 14, color: "E7D3BE", margin: 0,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.28, y: 3.0, w: 0.7, h: 0.035, fill: { color: "F3E0CC" },
    });
    c[4].forEach((line, j) => {
      const y = 3.28 + j * 0.72;
      s.addShape(pres.shapes.OVAL, {
        x: x + 0.3, y: y + 0.08, w: 0.14, h: 0.14, fill: { color: WHITE },
      });
      s.addText(line, {
        x: x + 0.58, y, w: 3.15, h: 0.4,
        fontFace: FONT, fontSize: 15, color: WHITE, margin: 0,
      });
    });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.46, y: 5.98, w: 12.4, h: 0.82,
    fill: { color: LEAF }, rectRadius: 0.08,
  });
  s.addText("三套系统可以分在不同服务器。免密靠票和浏览器完成，不需要装在同一台机器上。", {
    x: 0.72, y: 6.16, w: 11.9, h: 0.46,
    fontFace: FONT, fontSize: 15, color: GREEN, margin: 0,
  });
  footer(s, 3);
  s.addNotes("强调服务器分开不影响。DMS 一台，OA 另一台，竹云在 iam.weichai.com。免密靠的是票和浏览器，不是把三个系统装在一台机器上。");
}

// ---------- 4 两条路 ----------
{
  const s = pres.addSlide();
  chrome(s, "逻辑", "后面只保留两条登录路");
  const columns = [
    [0.46, GREEN, "新研发系统", "跟 DMS 接竹云", [
      "在竹云单独注册应用编号",
      "浏览器带着已有登录态去换票",
      "对方自己验票，按工号建立会话",
      "门户的登录票不带出 DMS",
    ]],
    [6.86, COPPER, "OA 和老系统", "用泛微的票", [
      "用 OA 登录名向 OA 要 ssoToken",
      "浏览器打开 OA，不再输 OA 密码",
      "老系统再走 OA 签发的 ticket",
      "ssoToken 只能进 OA，不能给别的系统",
    ]],
  ];
  columns.forEach((col) => {
    const x = col[0];
    card(s, x, 1.38, 6.02, 5.4, WHITE);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: x + 0.24, y: 1.58, w: 1.55, h: 0.36,
      fill: { color: col[1] }, rectRadius: 0.06,
    });
    s.addText(col[2], {
      x: x + 0.24, y: 1.62, w: 1.55, h: 0.28,
      fontFace: FONT, fontSize: 12, color: WHITE, bold: true, align: "center", margin: 0,
    });
    s.addText(col[3], {
      x: x + 1.95, y: 1.58, w: 3.8, h: 0.36,
      fontFace: FONT, fontSize: 16, color: GREEN, bold: true, margin: 0,
    });
    col[4].forEach((t, i) => {
      const y = 2.28 + i * 1.05;
      badge(s, x + 0.28, y, String(i + 1), col[1], WHITE);
      s.addText(t, {
        x: x + 0.92, y: y + 0.02, w: 4.8, h: 0.42,
        fontFace: FONT, fontSize: 15, color: INK, margin: 0,
      });
      if (i < 3) hairline(s, x + 0.92, y + 0.72, 4.7);
    });
  });
  footer(s, 4);
  s.addNotes("左路是以后每套自研系统都重复的合同。右路只覆盖 OA 和已经接在泛微上的系统。不要把新系统改去实现泛微的验票。");
}

// ---------- 5 泛微 ----------
{
  const s = pres.addSlide();
  chrome(s, "泛微", "OA 实际在用的是两张票");
  const tickets = [
    [0.46, "票一", "ssoToken", "只用来进入 OA 自己", [
      "门户服务器用这个人的 OA 登录名去要票",
      "浏览器打开 OA 后，不再输入 OA 密码",
      "这张票换不出「这个人是谁」",
    ]],
    [6.86, "票二", "ticket", "用来进入已经接好的老系统", [
      "浏览器里要先有 OA 会话",
      "再打开管理员配置的单点链接",
      "对方用原来的验票，代码不用改",
    ]],
  ];
  tickets.forEach((t) => {
    card(s, t[0], 1.38, 6.02, 3.42, WHITE);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: t[0] + 0.24, y: 1.58, w: 0.78, h: 0.32,
      fill: { color: SAND }, rectRadius: 0.05,
    });
    s.addText(t[1], {
      x: t[0] + 0.24, y: 1.6, w: 0.78, h: 0.28,
      fontFace: FONT, fontSize: 12, color: COPPER, bold: true, align: "center", margin: 0,
    });
    s.addText(t[2], {
      x: t[0] + 1.16, y: 1.54, w: 4.5, h: 0.4,
      fontFace: "Consolas", fontSize: 20, color: GREEN, bold: true, margin: 0,
    });
    s.addText(t[3], {
      x: t[0] + 0.28, y: 2.08, w: 5.45, h: 0.32,
      fontFace: FONT, fontSize: 14, color: COPPER, margin: 0,
    });
    t[4].forEach((line, i) => {
      const y = 2.58 + i * 0.64;
      s.addShape(pres.shapes.OVAL, {
        x: t[0] + 0.32, y: y + 0.08, w: 0.12, h: 0.12, fill: { color: GREEN },
      });
      s.addText(line, {
        x: t[0] + 0.58, y, w: 5.15, h: 0.36,
        fontFace: FONT, fontSize: 15, color: INK, margin: 0,
      });
    });
  });
  card(s, 0.46, 5.0, 6.02, 1.78, SAND);
  card(s, 6.86, 5.0, 6.02, 1.78, LEAF);
  s.addText("参数", {
    x: 0.72, y: 5.18, w: 5.4, h: 0.28,
    fontFace: FONT, fontSize: 12, color: COPPER, bold: true, margin: 0,
  });
  s.addText("要票用 OA 登录名，不用工号。登录名来自竹云，通常就是现在的 OA 账号。工号只用来在各系统之间识别同一个人。", {
    x: 0.72, y: 5.5, w: 5.5, h: 1.05,
    fontFace: FONT, fontSize: 14, color: INK, margin: 0,
  });
  s.addText("环境", {
    x: 7.12, y: 5.18, w: 5.4, h: 0.28,
    fontFace: FONT, fontSize: 12, color: GREEN, bold: true, margin: 0,
  });
  s.addText("生产环境的 Token 认证目前还关着。测试环境已经把取票到换出姓名走通。测试结论不能直接当生产结论。", {
    x: 7.12, y: 5.5, w: 5.5, h: 1.05,
    fontFace: FONT, fontSize: 14, color: INK, margin: 0,
  });
  footer(s, 5);
  s.addNotes("如果被问 OIDC、OAuth2：泛微产品里可以配，但要以认证服务管理里实际启用的为准。在启用之前，门户只做这两张票。测试环境地址 10.3.61.223，生产不能拿测试结论直接上线。");
}

// ---------- 6 竹云 ----------
{
  const s = pres.addSlide();
  chrome(s, "竹云", "新系统免密，靠的是浏览器里的登录态");
  const steps = [
    ["1", "人在门户登录", "门户向竹云核对账号，\n并发放只在门户内有效的会话。"],
    ["2", "浏览器留下登录态", "登录态在 iam.weichai.com，\n不在门户自己的域名上。"],
    ["3", "对方自己验票", "每个新系统单独注册。\n验票成功后按工号建立会话。"],
  ];
  steps.forEach((st, i) => {
    const x = 0.46 + i * 4.22;
    card(s, x, 1.38, 3.92, 3.55, WHITE);
    s.addShape(pres.shapes.OVAL, {
      x: x + 0.24, y: 1.6, w: 0.58, h: 0.58, fill: { color: i === 2 ? COPPER : GREEN },
    });
    s.addText(st[0], {
      x: x + 0.24, y: 1.72, w: 0.58, h: 0.36,
      fontFace: FONT, fontSize: 18, color: WHITE, bold: true, align: "center", margin: 0,
    });
    s.addText(st[1], {
      x: x + 0.24, y: 2.4, w: 3.45, h: 0.7,
      fontFace: FONT, fontSize: 18, color: GREEN, bold: true, margin: 0,
    });
    s.addText(st[2], {
      x: x + 0.24, y: 3.2, w: 3.45, h: 1.35,
      fontFace: FONT, fontSize: 15, color: INK, margin: 0,
    });
    if (i < 2) {
      s.addShape(pres.shapes.RIGHT_ARROW, {
        x: x + 3.96, y: 2.95, w: 0.22, h: 0.16,
        fill: { color: COPPER },
      });
    }
  });
  card(s, 0.46, 5.14, 12.4, 1.64, LEAF);
  const notes = [
    ["人员", "竹云推送部门和账号，与公司人员一致。"],
    ["换票", "门户服务器不能代替浏览器去换票。"],
    ["退出", "要让浏览器打开竹云的全局注销。"],
  ];
  notes.forEach((n, i) => {
    const x = 0.72 + i * 4.05;
    s.addText(n[0], {
      x, y: 5.32, w: 3.7, h: 0.3,
      fontFace: FONT, fontSize: 13, color: COPPER, bold: true, margin: 0,
    });
    s.addText(n[1], {
      x, y: 5.68, w: 3.75, h: 0.8,
      fontFace: FONT, fontSize: 14, color: INK, margin: 0,
    });
  });
  footer(s, 6);
  s.addNotes("应用编号 LovolDMS 只属于门户。下一套系统要新编号。票据大约 16 分钟，所以跳转时换新的；系统内部会话可以更长，建议 8 小时。");
}

// ---------- 7 现状 ----------
{
  const s = pres.addSlide();
  chrome(s, "现状", "DMS 已经有入口，免密还没覆盖 OA");
  card(s, 0.46, 1.38, 6.12, 5.4, WHITE);
  card(s, 6.76, 1.38, 6.12, 5.4, WHITE);
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.7, y: 1.58, w: 1.15, h: 0.34,
    fill: { color: LEAF }, rectRadius: 0.05,
  });
  s.addText("已经在用", {
    x: 0.7, y: 1.6, w: 1.15, h: 0.3,
    fontFace: FONT, fontSize: 12, color: GREEN, bold: true, align: "center", margin: 0,
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 7.0, y: 1.58, w: 2.15, h: 0.34,
    fill: { color: SAND }, rectRadius: 0.05,
  });
  s.addText("还没有成为员工路径", {
    x: 7.0, y: 1.6, w: 2.15, h: 0.3,
    fontFace: FONT, fontSize: 12, color: COPPER, bold: true, align: "center", margin: 0,
  });
  const done = [
    "员工用竹云账号登录门户",
    "人员、部门自动与公司同步",
    "后台可以维护系统入口",
    "点已登记的竹云系统会先换票再跳转",
    "通知、图库、看板等院内内容留在门户",
  ];
  const notyet = [
    "OA 入口仍是普通网址",
    "多数老系统打开后还要再登录",
    "分组和可见范围已写好，未上服务器",
    "CAS、页面上的快捷登录未作为主路径",
    "还没有从 OA 点进门户的验票地址",
  ];
  done.forEach((t, i) => {
    const y = 2.2 + i * 0.82;
    s.addShape(pres.shapes.OVAL, {
      x: 0.74, y: y + 0.04, w: 0.32, h: 0.32, fill: { color: GREEN },
    });
    s.addText("✓", {
      x: 0.74, y: y + 0.06, w: 0.32, h: 0.28,
      fontFace: FONT, fontSize: 12, color: WHITE, align: "center", margin: 0,
    });
    s.addText(t, {
      x: 1.22, y, w: 5.05, h: 0.42,
      fontFace: FONT, fontSize: 15, color: INK, margin: 0,
    });
  });
  notyet.forEach((t, i) => {
    const y = 2.2 + i * 0.82;
    s.addShape(pres.shapes.OVAL, {
      x: 7.04, y: y + 0.04, w: 0.32, h: 0.32, fill: { color: SAND },
      line: { color: COPPER, width: 1.25 },
    });
    s.addText(t, {
      x: 7.52, y, w: 5.05, h: 0.42,
      fontFace: FONT, fontSize: 15, color: INK, margin: 0,
    });
  });
  footer(s, 7);
  s.addNotes("应用目录迁移还没上生产。上线后现有卡片默认仍是普通链接，不会突然改成失败的免密。谁能改入口，仍用现在的菜单权限。谁能看见入口，沿用全员、部门、角色。");
}

// ---------- 8 原因 ----------
{
  const s = pres.addSlide();
  chrome(s, "现状", "点进 OA 还要再输密码，是因为票没送过去");
  card(s, 0.46, 1.36, 12.4, 1.28, WHITE);
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.68, y: 1.56, w: 0.92, h: 0.32,
    fill: { color: SAND }, rectRadius: 0.05,
  });
  s.addText("原因", {
    x: 0.68, y: 1.58, w: 0.92, h: 0.28,
    fontFace: FONT, fontSize: 12, color: COPPER, bold: true, align: "center", margin: 0,
  });
  s.addText("门户登录成功，只说明竹云认了这个浏览器。OA 不认门户的会话，也不认竹云的登录态。现在的按钮打开的是 OA 自己的登录页。", {
    x: 1.76, y: 1.52, w: 10.8, h: 0.95,
    fontFace: FONT, fontSize: 15, color: INK, margin: 0,
  });
  const reasons = [
    [SAND, "现在", "外链打开对方首页", "没有 ssoToken，也没有 ticket，所以出现登录框。"],
    [WHITE, "进 OA", "现取 ssoToken 再跳转", "用 OA 登录名向 OA 要票，浏览器打开 OA。"],
    [WHITE, "进老系统", "先有 OA 会话再跳单点链接", "对方沿用原来的验票，不必改代码。"],
  ];
  reasons.forEach((r, i) => {
    const x = 0.46 + i * 4.22;
    card(s, x, 2.86, 3.92, 3.9, r[0]);
    s.addText("0" + (i + 1), {
      x: x + 0.24, y: 3.06, w: 1.2, h: 0.3,
      fontFace: FONT, fontSize: 13, color: COPPER, bold: true, margin: 0,
    });
    s.addText(r[1], {
      x: x + 0.24, y: 3.4, w: 3.45, h: 0.32,
      fontFace: FONT, fontSize: 13, color: MUTED, margin: 0,
    });
    s.addText(r[2], {
      x: x + 0.24, y: 3.82, w: 3.45, h: 1.15,
      fontFace: FONT, fontSize: 18, color: GREEN, bold: true, margin: 0,
    });
    s.addText(r[3], {
      x: x + 0.24, y: 5.15, w: 3.45, h: 1.2,
      fontFace: FONT, fontSize: 15, color: INK, margin: 0,
    });
    if (i < 2) {
      s.addShape(pres.shapes.RIGHT_ARROW, {
        x: x + 3.96, y: 4.58, w: 0.22, h: 0.16,
        fill: { color: COPPER },
      });
    }
  });
  footer(s, 8);
  s.addNotes("这不是账号密码填错。学习、ITSM、法务如果没在竹云实现换票，走竹云中转也会再登录，那是对方的事。接在泛微上的系统走右边这两步。");
}

// ---------- 9 常见做法 ----------
{
  const s = pres.addSlide();
  chrome(s, "对照", "这和常见的企业做法是同一类");
  const rows = [
    ["01", "一个身份源认人", "账号和组织只维护一份，各系统不另发账号。", "对应竹云"],
    ["02", "每个系统自己验票", "门户不发万能票。对方核对身份源后，自己登录。", "对应新系统"],
    ["03", "老系统留原协议", "存量系统继续用原票，门户只把浏览器送过去。", "对应泛微存量"],
    ["04", "门户是入口", "门户只显示入口，业务数据仍留在各自系统。", "对应 DMS"],
  ];
  rows.forEach((r, i) => {
    const y = 1.36 + i * 1.36;
    card(s, 0.46, y, 12.4, 1.24, WHITE);
    badge(s, 0.7, y + 0.39, r[0], i % 2 === 0 ? GREEN : COPPER, WHITE);
    s.addText(r[1], {
      x: 1.38, y: y + 0.18, w: 3.7, h: 0.88,
      fontFace: FONT, fontSize: 18, color: GREEN, bold: true, margin: 0, valign: "middle",
    });
    s.addText(r[2], {
      x: 5.15, y: y + 0.18, w: 5.15, h: 0.88,
      fontFace: FONT, fontSize: 14, color: INK, margin: 0, valign: "middle",
    });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 10.5, y: y + 0.4, w: 2.1, h: 0.42,
      fill: { color: i % 2 === 0 ? LEAF : SAND }, rectRadius: 0.06,
    });
    s.addText(r[3], {
      x: 10.5, y: y + 0.46, w: 2.1, h: 0.3,
      fontFace: FONT, fontSize: 12, color: i % 2 === 0 ? GREEN : COPPER, bold: true, align: "center", margin: 0,
    });
  });
  footer(s, 9);
  s.addNotes("新系统目前用竹云的 REST，不是 OIDC。IAM 管理员没有要求改协议之前，不必为了更主流先改登录。门户自己当身份源这条不采用。");
}

// ---------- 10 后续 ----------
{
  const s = pres.addSlide();
  chrome(s, "后续", "按这个顺序做，不并在一次发布里");
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0.9, y: 1.7, w: 0.035, h: 4.7, fill: { color: "D5C4AE" },
  });
  const steps = [
    ["1", "应用目录上线", "现有卡片先保持普通链接。后台可以分组、指定谁能看见。"],
    ["2", "工号收成独立字段", "登录和换票用同一套找人规则。做完再抽出给下一套系统用的认证程序。"],
    ["3", "测试环境做 OA 跳转", "用 OA 登录名要票，浏览器进入 OA。没有真实系统地址时，先对模拟页验收。"],
    ["4", "正式环境确认一次", "无痕进入 OA 或一个老系统，不再出现登录页，再改正式首页。"],
  ];
  steps.forEach((st, i) => {
    const y = 1.36 + i * 1.36;
    card(s, 1.4, y, 11.46, 1.24, WHITE);
    s.addShape(pres.shapes.OVAL, {
      x: 0.68, y: y + 0.38, w: 0.5, h: 0.5, fill: { color: i === 3 ? COPPER : GREEN },
    });
    s.addText(st[0], {
      x: 0.68, y: y + 0.48, w: 0.5, h: 0.32,
      fontFace: FONT, fontSize: 16, color: WHITE, bold: true, align: "center", margin: 0,
    });
    s.addText(st[1], {
      x: 1.68, y: y + 0.18, w: 10.8, h: 0.4,
      fontFace: FONT, fontSize: 18, color: GREEN, bold: true, margin: 0,
    });
    s.addText(st[2], {
      x: 1.68, y: y + 0.64, w: 10.8, h: 0.4,
      fontFace: FONT, fontSize: 15, color: INK, margin: 0,
    });
  });
  footer(s, 10);
  s.addNotes("第 3 步可以和第 1 步并行，不依赖业务台账。第 4 步被生产开关挡住。新研发系统的复制放在第 2 步的认证程序完成之后。");
}

// ---------- 11 配合 ----------
{
  const s = pres.addSlide();
  chrome(s, "需要配合", "正式免密开放前，先过这两条");
  const asks = [
    [GREEN, "OA 管理员", "生产打开 Token 认证；白名单只加门户服务器出口；提供应用编号和老系统的验票地址。"],
    [GREEN2, "IAM 管理员", "给下一套研发系统发放竹云应用编号。成品系统若支持标准协议，在应用中心配置。"],
    [COPPER, "院内业务", "补充系统名单：谁在用、现在从哪进、希望放在哪个场景。"],
  ];
  asks.forEach((a, i) => {
    const y = 1.36 + i * 1.18;
    card(s, 0.46, y, 12.4, 1.06, WHITE);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 0.66, y: y + 0.3, w: 1.85, h: 0.44,
      fill: { color: a[0] }, rectRadius: 0.06,
    });
    s.addText(a[1], {
      x: 0.66, y: y + 0.38, w: 1.85, h: 0.3,
      fontFace: FONT, fontSize: 13, color: WHITE, bold: true, align: "center", margin: 0,
    });
    s.addText(a[2], {
      x: 2.75, y: y + 0.22, w: 9.8, h: 0.64,
      fontFace: FONT, fontSize: 15, color: INK, margin: 0, valign: "middle",
    });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.46, y: 4.98, w: 12.4, h: 1.8,
    fill: { color: GREEN }, rectRadius: 0.1,
  });
  s.addText("通过标准", {
    x: 0.72, y: 5.14, w: 3, h: 0.3,
    fontFace: FONT, fontSize: 13, color: COPPER_SOFT, bold: true, margin: 0,
  });
  const gates = [
    "无痕窗口从门户进入 OA，不再出现 OA 登录页",
    "再进入一个正在使用的老系统，也不再出现该系统的登录页",
    "没过之前，正式首页保持普通链接",
  ];
  gates.forEach((g, i) => {
    const y = 5.52 + i * 0.36;
    s.addShape(pres.shapes.OVAL, {
      x: 0.76, y: y + 0.06, w: 0.14, h: 0.14, fill: { color: COPPER },
    });
    s.addText(g, {
      x: 1.06, y, w: 11.4, h: 0.32,
      fontFace: FONT, fontSize: 14, color: WHITE, margin: 0,
    });
  });
  footer(s, 11);
  s.addNotes("结束时把通过标准再念一遍。新系统的通过标准另两条：从门户无痕进入且不再输密码；从该系统退出后，门户需要重新认证。");
}

pres.writeFile({ fileName: "研究总院研发门户汇报.pptx" })
  .then(() => console.log("wrote pptx"))
  .catch((err) => {
    console.error(err);
    process.exit(1);
  });
