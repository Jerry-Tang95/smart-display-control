// Built-in editorial content is independent of the operator's media library.
(() => {
  "use strict";
  const base = new URL(".", document.currentScript.src).href;
  const departments = { jaw: "颌面外科", plastic: "整形外科", aesthetic: "无创科", skin: "皮肤科" };
  const jawGroups = { orthognathic: "正颌", maxillofacial: "颌面", genioplasty: "颏成型" };
  const regions = {
    brow: "额部",
    eyes: "眼周",
    nose: "鼻部",
    cheek: "颧颊",
    skin: "肤质",
    jaw: "下颌",
    chin: "颏部",
  };
  const sections = {
    cases: ["案例展示", "images", "CASE GALLERY"],
    projects: ["项目介绍", "layers", "TREATMENTS"],
    doctors: ["医生团队", "stethoscope", "OUR TEAM"],
    hospital: ["走进广大", "landmark", "OUR HOSPITAL"],
    studio: ["互动体验", "sparkles", "STUDIO"],
  };
  const portraits = [
    [
      "jaw",
      "outline",
      "侧面的起伏",
      "正面与侧面",
      "正面",
      "侧面",
      "她想说清楚自己在意的侧脸。把两张图并排看，先找到下巴最靠前的一点，再顺着下缘看到耳下。换个角度，留意原本被正面遮住的线条。",
      "面诊时，医生怎样结合正面和侧面观察颏部？",
    ],
    [
      "jaw",
      "jaw",
      "耳下的转折",
      "下颌角与下颌缘",
      "斜侧面",
      "侧面",
      "拍照时，他特别留意耳朵下方的转角。把视线从耳垂移到下巴，试着指出自己关心的是转折处，还是向前延伸的整段边线。",
      "下颌角和下颌缘分别在哪里？",
    ],
    [
      "plastic",
      "eyes",
      "睁眼与闭眼",
      "眼睑的动态细节",
      "睁眼",
      "闭眼",
      "她关心眼睛睁开时的线条，也想知道轻轻闭眼时是什么样。拖动分界线，观察同一只眼睛在两个瞬间的上睑与眼尾。",
      "眼部面诊时，除了睁眼还会观察哪些动作？",
    ],
    [
      "plastic",
      "nose",
      "鼻尖的角度",
      "鼻背、鼻尖与侧面",
      "斜侧面",
      "侧面",
      "她想把对鼻形的想法讲得更清楚。先从斜侧面看鼻背的光影，再切到侧面，观察从眉间到鼻尖的转折。",
      "怎样向医生描述我在意的鼻背和鼻尖？",
    ],
    [
      "aesthetic",
      "expression",
      "笑起来的瞬间",
      "放松与微笑",
      "放松",
      "微笑",
      "她在意的是笑起来时眼尾和面颊的细节。将滑块慢慢推过眼角，再经过嘴角，找到表情变化最明显的地方。",
      "哪些细节适合在做表情时和医生讨论？",
    ],
    [
      "aesthetic",
      "volume",
      "面颊的光影",
      "不同角度下的面部层次",
      "正面",
      "斜侧面",
      "她很喜欢自己的笑容，也想了解面颊在不同角度下的样子。看看光落在哪里，明暗交界又在哪里，试着用自己的话描述。",
      "如果希望保留原来的表情，面诊时该怎么沟通？",
    ],
    [
      "skin",
      "skin",
      "同一张脸，两束光",
      "色斑与光线",
      "柔和光",
      "侧光",
      "她发现窗边和室内的照片很不一样。这组图只改变了照明。左右拖动，在同一处面颊上寻找光线带来的明暗变化。",
      "记录色斑变化时，如何让两次拍摄更方便比较？",
    ],
    [
      "skin",
      "texture",
      "靠近一点看",
      "面颊纹理与痘印",
      "整体",
      "局部",
      "他想区分远看时的肤色和近看时的局部纹理。先观察整张脸，再放大右侧面颊，把最关心的细节讲给医生听。",
      "痘印的颜色和局部凹凸，面诊时应如何分别描述？",
    ],
  ];
  const topics = [
    [
      0,
      "jaw chin",
      "正颌与面部比例",
      "正面、侧面与动态观察",
      "从不同视角描述你最在意的面部关系。可以先看正面中线，再看侧面上下颌的位置，最后说说日常有哪些困扰。",
      "我需要做哪些检查，才能了解上下颌的情况？",
      "jaw", "orthognathic",
    ],
    [
      1,
      "jaw",
      "下颌角与下颌缘",
      "耳下转折与下巴之间的线条",
      "从耳下转角沿下颌缘向前观察。在立体展台切换左右视角，可以看到同一段轮廓从不同方向呈现的形态。",
      "面诊会怎样区分骨骼轮廓和软组织的影响？",
      "jaw", "maxillofacial",
    ],
    [
      1,
      "cheek",
      "颧骨与颧弓",
      "面中部的宽度与转折",
      "关注正面时的外侧轮廓，也看看斜侧方颧部与面颊的衔接。可以在立体展台单独点亮颧骨，再转到侧面。",
      "我在意的是正面宽度还是斜侧面的突出感？",
      "jaw", "maxillofacial",
    ],
    [
      0,
      "chin",
      "颏成型与颏部形态",
      "下巴的长度、位置与衔接",
      "先找到下巴的正中位置，换到侧面，观察它和嘴唇、颈部之间的相对关系。把自己想保留的特点也告诉医生。",
      "颏部面诊时需要同时看哪些角度？",
      "jaw", "genioplasty",
    ],
    [
      2,
      "eyes",
      "眼部整形",
      "上睑线条与眼神",
      "从平视到轻闭眼，关注眼睑在动作中的细节。可以向医生说明自己的日常习惯、在意的地方，以及希望保留的眼形特点。",
      "眼部项目有哪些适用条件、限制和风险？",
    ],
    [
      3,
      "nose",
      "鼻部整形",
      "鼻背、鼻尖与整体轮廓",
      "将正面、斜侧面和侧面放在一起讨论，分别说说自己怎么看鼻梁、鼻尖和鼻翼，也可以带上功能方面的疑问。",
      "不同的鼻部方案各有哪些限制？",
    ],
    [
      5,
      "cheek jaw",
      "面部提升",
      "面颊与下颌缘的衔接",
      "把平视和做表情时关心的部位分开说。面诊时可以讨论切口、恢复安排、可能的风险和其他选择。",
      "有哪些不同的处理方式，恢复安排有什么区别？",
      "plastic",
    ],
    [
      4,
      "brow eyes",
      "表情纹与动态观察",
      "笑、抬眉、放松的瞬间",
      "从真实表情出发。说清哪些线条在放松时就能看到，哪些在做动作时才出现，以及自己最想保留的表情。",
      "有哪些选择会影响表情，可能的风险是什么？",
    ],
    [
      5,
      "chin cheek nose",
      "注射塑形咨询",
      "局部轮廓与整体协调",
      "先讨论关注的区域和想保留的特点。了解材料信息、适用条件、风险与替代选择，再决定是否进一步咨询。",
      "怎样核对材料、适用范围和风险？",
    ],
    [
      6,
      "skin",
      "色斑与肤色",
      "记录位置和时间变化",
      "观察色泽不均的位置、范围和出现时间。比较照片时先看看光源、角度是否相同，面诊时可以补充变化过程。",
      "医生会怎样了解色斑类型和变化过程？",
    ],
    [
      7,
      "skin",
      "痤疮与痘印",
      "从整体到局部",
      "从整张脸看到局部，分别描述现在的皮肤状态和过去留下的印记。可以和医生说说反复出现的部位、频率和护理经历。",
      "哪些信息有助于医生了解我以往的皮肤状态？",
    ],
    [
      6,
      "skin",
      "光电项目咨询",
      "面诊前的三个问题",
      "可以先问清项目针对什么问题、哪些情况不适合、可能有什么反应。再结合自己的日常安排，了解复诊和护理要求。",
      "我需要了解哪些限制、可能的反应和护理安排？",
    ],
  ];
  // These are virtual guides, never biographies, portraits or quotes attributed to real clinicians.
  const team = [
    [
      "jaw",
      "颌面外科医生",
      "正颌 · 颌面 · 颏成型",
      "想了解的是正侧面比例、颧部，还是下颌缘？可以先在立体展台找到相应位置，再带着问题面诊。",
    ],
    [
      "plastic",
      "整形外科医生",
      "眼部 · 鼻部 · 面部提升",
      "可以从日常最熟悉的表情和角度聊起。除了想了解的变化，也可以说说最希望保留的个人特点。",
    ],
    [
      "aesthetic",
      "无创科医生",
      "表情纹 · 注射塑形方向",
      "微笑、抬眉、放松，各自有什么不同？把静态和动态的关注点分开，再了解适用范围和可能的风险。",
    ],
    [
      "skin",
      "皮肤科医生",
      "色斑 · 痤疮 · 光电方向",
      "描述出现的时间和变化经过，也可以聊聊近期用过的护肤品、既往护理经历和在意的皮肤细节。",
    ],
  ];
  const split = (art, side, caption = "") => ({ art, side, caption, kind: "image" });
  const catalog = {
    cases: portraits.map(([department, art, title, subtitle, a, b, body, question], i) => ({
      department,
      jaw_groups: art === "outline" ? ["orthognathic", "genioplasty"] : art === "jaw" ? ["maxillofacial"] : [],
      title,
      subtitle,
      body,
      question,
      media: [split(art, 0, a), split(art, 1, b)],
      topic: i,
      slide: ["expression", "eyes", "skin"].includes(art),
    })),
    projects: topics.map(([i, areas, title, subtitle, body, question, department, group]) => ({
      department: department || portraits[i][0],
      jaw_groups: group ? [group] : [],
      title,
      subtitle,
      body,
      question,
      regions: areas.split(" "),
      media: [split(portraits[i][1], group && (areas === "cheek" || areas === "jaw chin") ? 0 : 1)],
      topic: i,
    })),
    doctors: team.map(([department, title, subtitle, body], i) => ({
      department,
      jaw_groups: department === "jaw" ? Object.keys(jawGroups) : [],
      title,
      subtitle,
      body,
      question: "初次面诊前，可以先准备哪些问题？",
      media: [split("team" + (1 + Math.floor(i / 2)), i % 2)],
    })),
    hospital: [
      [
        "city",
        "广州 · 荔湾",
        "广州广大医院",
        "医院坐落在广州市荔湾区西湾路 138 号。从医院沿革开始，了解四个科室各自的面诊方向。",
        "intro",
      ],
      [
        "care",
        "医院沿革",
        "从职工医院到西湾路",
        "医院的故事，从广州水泥股份有限公司职工医院开始。",
        "timeline",
      ],
      ["cover", "四个科室", "按科室探索", "点选一个科室，看看你关心的项目。", "departments"],
    ].map(([art, title, subtitle, body, story]) => ({
      title,
      subtitle,
      body,
      story,
      media: [{ kind: "image", art }],
    })),
  };
  const build = (config) => {
    const result = {};
    for (const [kind, examples] of Object.entries(catalog)) {
      result[kind] = [
        ...config.cards.filter((c) => c.kind === kind && !c.hidden),
        ...(config.samples.includes(kind) ? examples.map((c) => ({ ...c, sample: true })) : []),
      ].map((c, i) => ({ ...c, kind, id: i }));
    }
    // Display labels on the expanded project directory follow their owning doctor.
    // The phone already receives a reduced directory with those labels included.
    const doctors = new Map(result.doctors.filter((c) => c.profile).map((c) => [c.ref, c]));
    for (const c of result.doctors) {
      if (c.sample || !c.media) continue; // The phone guide receives labels only.
      // A shared file can also be a case or a project. Only doctor views use these previews.
      c.media = c.media.map((m, i) => m.kind === "image"
        ? { ...m, doctor: true, portrait: i === 0 ? c.profile : undefined }
        : m);
    }
    for (const c of result.projects) {
      if (c.feature) c.specialist = doctors.get(c.feature.doctor)?.title;
    }
    return result;
  };
  const defaults = { camera: 1, idle: 90, samples: Object.keys(catalog), cards: [] };
  // A phone receives only these public directory fields. Free text stays on
  // the device. Full-width keyboard input and terms in either order work too.
  const normalize = (text) => text.normalize("NFKC").toLowerCase().trim();
  function searchable(card) {
    if (typeof card === "string") return normalize(card);
    return normalize([
      departments[card.department] || "广大医院",
      ...(card.jaw_groups || []).map((key) => jawGroups[key]),
      sections[card.kind][0], card.title, card.subtitle, card.profile?.role, card.specialist,
    ].join("")).replace(/\s/g, "");
  }
  function matches(text, term) {
    return normalize(term).split(/\s+/).every((part) => text.includes(part));
  }
  window.Guangda = { base, build, departments, jawGroups, sections, defaults, regions, searchable, matches };
})();
