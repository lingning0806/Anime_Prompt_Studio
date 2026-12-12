// Shared cross-page state & persistent sidebar for Anime Prompt Studio (8199)
const STORE_KEY = "anime_prompt_studio_state_v2";
const STUDIO_PACK_CAPS = { loaded: false, packs: [], allPacks: [], dlcPages: [], enablesNsfwFilter: false, hasInsertionStudio: false, hasMaleFxNsfw: false, guards: {} };

let STUDIO_TITLE = "星映 · Konstellation Atelier";
let STUDIO_COMFY_URL = "http://127.0.0.1:8188";
let DEFAULT_CHAR_MODE = "general";
let PRESET_CHARACTERS_LIST = [];
let CHARACTERS_LIST = [
  { id: "general", label: "🌐 通用 Danbooru", short_label: "🌐 通用", header: "masterpiece, best quality, newest, absurdres, highres", is_char_mode: false },
  { id: "scenery", label: "🌄 纯背景与光影", short_label: "🌄 纯背景", header: "", is_char_mode: false },
];

function escapeHtml(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

async function copyTextSafe(text, toastMsg) {
  const val = String(text == null ? "" : text);
  let ok = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(val);
      ok = true;
    }
  } catch (e) {}
  if (!ok) {
    try {
      const ta = document.createElement("textarea");
      ta.value = val;
      ta.style.cssText = "position:fixed;top:-9999px;left:-9999px;opacity:0;";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ok = document.execCommand("copy");
      ta.remove();
    } catch (e) {}
  }
  if (toastMsg) showToast(ok ? toastMsg : "复制失败，请手动选中复制");
  return ok;
}

// Single-source-of-truth outfit modifier presets (shared by workbench.html & assets/wardrobe.html)
const STUDIO_DECO_TYPES = [
  {
    "id": "star",
    "name": "星辰 / 六芒星纹身",
    "tag": "star tattoo",
    "kind": "tattoo",
    "nsfw": false
  },
  {
    "id": "flower",
    "name": "蔷薇 / 花卉纹身",
    "tag": "flower tattoo",
    "kind": "tattoo",
    "nsfw": false
  },
  {
    "id": "butterfly",
    "name": "蝴蝶纹身",
    "tag": "butterfly tattoo",
    "kind": "tattoo",
    "nsfw": false
  },
  {
    "id": "tribal",
    "name": "神秘魔纹 / 图腾印记",
    "tag": "tribal tattoo, body markings",
    "kind": "tattoo",
    "nsfw": false
  },
  {
    "id": "barcode",
    "name": "条形码 / 编号印记",
    "tag": "barcode tattoo, number tattoo",
    "kind": "tattoo",
    "nsfw": false
  },
  {
    "id": "cyber_circuit",
    "name": "赛博荧光电路纹",
    "tag": "glowing tattoo, body markings",
    "kind": "tattoo",
    "nsfw": false
  },
  {
    "id": "teardrop",
    "name": "月牙 / 泪滴小印记",
    "tag": "crescent facial mark, teardrop tattoo",
    "kind": "tattoo",
    "nsfw": false
  },
  {
    "id": "body_chain",
    "name": "细链身体链",
    "tag": "body chain",
    "kind": "acc",
    "nsfw": false
  },
  {
    "id": "lace_garter",
    "name": "蕾丝腿环 / 吊袜带",
    "tag": "garter straps, bridal garter",
    "kind": "acc",
    "nsfw": false
  },
  {
    "id": "bandaid",
    "name": "创可贴 / 绷带",
    "tag": "bandaid",
    "kind": "acc",
    "nsfw": false
  },
  {
    "id": "star_gems",
    "name": "星钻 / 珍珠贴饰",
    "tag": "star facial mark, pearl jewelry",
    "kind": "acc",
    "nsfw": false
  }
];
const STUDIO_DECO_PARTS = [
  {
    "id": "chest",
    "name": "胸口 / 锁骨（需露锁骨）",
    "tattooTag": "chest tattoo",
    "accTag": "on chest",
    "nsfw": false
  },
  {
    "id": "shoulder",
    "name": "肩头（需露肩）",
    "tattooTag": "shoulder tattoo",
    "accTag": "on shoulder",
    "nsfw": false
  },
  {
    "id": "neck",
    "name": "颈侧",
    "tattooTag": "neck tattoo",
    "accTag": "on neck",
    "nsfw": false
  },
  {
    "id": "cheek",
    "name": "脸颊 / 眼下",
    "tattooTag": "facial mark",
    "accTag": "on face",
    "nsfw": false
  },
  {
    "id": "back",
    "name": "后背（需露背）",
    "tattooTag": "back tattoo",
    "accTag": "on back",
    "nsfw": false
  },
  {
    "id": "arm",
    "name": "手臂 / 手腕",
    "tattooTag": "arm tattoo",
    "accTag": "on arm",
    "nsfw": false
  },
  {
    "id": "leg",
    "name": "大腿 / 腿部（需露腿）",
    "tattooTag": "leg tattoo",
    "accTag": "on leg",
    "nsfw": false
  },
  {
    "id": "hand",
    "name": "手背",
    "tattooTag": "hand tattoo",
    "accTag": "on hand",
    "nsfw": false
  }
];
const STUDIO_DECO_FINISHES = [
  { id: "default", name: "默认自然色", tag: "" },
  { id: "pink", name: "粉红微光", tag: "pink, glowing tattoo" },
  { id: "black", name: "暗黑墨线", tag: "black" },
  { id: "gold", name: "鎏金微光", tag: "gold, glowing tattoo" },
  { id: "crimson", name: "绯红印记", tag: "red" },
  { id: "ice_blue", name: "冰蓝荧光", tag: "light blue, glowing tattoo" },
];
const STUDIO_DECO_REVEALS = [
  {
    "id": "direct",
    "name": "裸露直显（无遮挡）",
    "short": "",
    "tag": "",
    "nsfw": false
  },
  {
    "id": "glow_through",
    "name": "✨ 隔衣荧光透出（不改原服装）",
    "short": "隔衣透光",
    "tag": "(glowing tattoo:1.35), (glowing through clothes:1.35), (light shining through clothes:1.3), glowing",
    "nsfw": false
  },
  {
    "id": "sheer_pantyhose",
    "name": "🕸️ 透黑丝 / 丝袜隐现",
    "short": "透丝隐现",
    "tag": "(tattoo visible through pantyhose:1.35), (tattoo visible through clothes:1.3), sheer pantyhose, see-through",
    "nsfw": false
  },
  {
    "id": "sheer_clothes",
    "name": "🌫️ 薄纱 / 半透衣料隐现",
    "short": "薄纱隐现",
    "tag": "(tattoo visible through clothes:1.35), (see-through clothes:1.3), translucent fabric",
    "nsfw": false
  },
  {
    "id": "cutout_peek",
    "name": "✂️ 局部开窗 / 掀衣微露",
    "short": "开窗微露",
    "tag": "__PART_CUTOUT__",
    "nsfw": false
  }
];
const STUDIO_CUTOUT_PRESETS = [
  {
    "id": "cut_torn_clothes",
    "name": "衣物破损 / 战损",
    "tag": "(torn clothes:1.3), battle damage, tattered hem",
    "nsfw": false
  },
  {
    "id": "cut_off_shoulder",
    "name": "单肩滑落 / 露肩",
    "tag": "(off shoulder:1.25), strap slip, bare shoulders",
    "nsfw": false
  },
  {
    "id": "cut_loose_collar",
    "name": "领口微敞",
    "tag": "(unbuttoned collar:1.25), loose neckline, collarbone",
    "nsfw": false
  },
  {
    "id": "cut_chest_keyhole",
    "name": "胸口镂空",
    "tag": "(chest cutout:1.3), keyhole neckline",
    "nsfw": false
  },
  {
    "id": "cut_high_slit",
    "name": "高开衩裙摆",
    "tag": "(high side slit:1.3), bare thigh visible",
    "nsfw": false
  },
  {
    "id": "cut_wet_patches",
    "name": "💧 局部水渍湿痕（贴肤色差）",
    "tag": "(wet clothes:1.25), dark wet patches on fabric, soaked clinging fabric, wet spot, translucent when wet",
    "nsfw": false
  },
  {
    "id": "cut_water_droplets",
    "name": "💦 满身水珠滴落（深色/漆皮通用）",
    "tag": "(wet:1.2), (water droplets on skin:1.25), dripping water, glistening wet skin, wet hair strands clinging to skin, glossy highlights",
    "nsfw": false
  },
  {
    "id": "cut_backless",
    "name": "大露背剪裁",
    "tag": "(backless cutout:1.3), bare back",
    "nsfw": false
  },
  {
    "id": "cut_waist_cutout",
    "name": "腰侧镂空",
    "tag": "(side waist cutout:1.3), midriff glimpse",
    "nsfw": false
  },
  {
    "id": "cut_lace_trim",
    "name": "暗黑蕾丝镶边",
    "tag": "(black lace trim:1.2), delicate lace edges",
    "nsfw": false
  },
  {
    "id": "cut_gold_chains",
    "name": "细链流苏挂饰",
    "tag": "(delicate hanging metal chains:1.2), ornamental tassels",
    "nsfw": false
  }
];
const STUDIO_SPECIES_PRESETS = [
  {
    "id": "sp_cat",
    "name": "🐱 猫娘",
    "tag": "(cat ears:1.3), animal ears, (cat tail:1.25)"
  },
  {
    "id": "sp_fox",
    "name": "🦊 狐娘",
    "tag": "(fox ears:1.3), animal ears, (fox tail:1.3), fluffy tail"
  },
  {
    "id": "sp_wolf",
    "name": "🐺 狼娘",
    "tag": "(wolf ears:1.3), animal ears, (wolf tail:1.3), bushy tail"
  },
  {
    "id": "sp_rabbit",
    "name": "🐰 兔娘（真耳）",
    "tag": "(rabbit ears:1.3), upright animal ears, (rabbit tail:1.25), fluffy tail"
  },
  {
    "id": "sp_elf",
    "name": "🧝 精灵（尖耳）",
    "tag": "(long pointy ears:1.35), elf"
  },
  {
    "id": "sp_demon",
    "name": "😈 魔族 / 魅魔",
    "tag": "(demon horns:1.3), curved horns, (small demon wings:1.25), low wings, bat wings, (demon tail:1.3), (heart-shaped tail tip:1.25), spade tail, pointy ears"
  },
  {
    "id": "sp_dragon",
    "name": "🐉 龙娘",
    "tag": "(dragon horns:1.3), curved horns, (dragon tail:1.3)"
  },
  {
    "id": "sp_angel",
    "name": "👼 天使（圣洁白翼）",
    "tag": "(angel wings:1.3), spread white feathered wings, (golden halo:1.25), glowing halo"
  },
  {
    "id": "sp_fallen",
    "name": "🖤 堕天使（黑翼）",
    "tag": "(black wings:1.3), spread feathered wings, (broken dark halo:1.3), cracked black halo"
  },
  {
    "id": "sp_vampire",
    "name": "🦇 吸血鬼",
    "tag": "(fangs:1.25), pointy ears, pale skin"
  },
  {
    "id": "sp_android",
    "name": "🤖 机娘 / 人造人",
    "tag": "(doll joints:1.25), (mechanical parts:1.2), android"
  },
  {
    "id": "sp_deity",
    "name": "✨ 星穹神明（浮空光环）",
    "tag": "(astrolabe halo:1.3), floating golden starlight halo, floating starlight, ethereal aura"
  }
];

// Secondary fine-tuning schemas for species & hand gestures (shared by main & secondary character menus)
const STUDIO_HAND_WEIGHT_TIERS = [
  { id: "1.25", label: "标准 1.25", val: 1.25 },
  { id: "1.35", label: "强化 1.35", val: 1.35 },
  { id: "1.45", label: "极强 1.45", val: 1.45 },
];

const STUDIO_MOD_SUBS = {
  "sp_demon": {
    "kind": "species",
    "groups": [
      {
        "key": "horns",
        "label": "恶魔角样式",
        "default": "curved",
        "options": [
          {
            "id": "curved",
            "label": "经典弯角",
            "tag": "(demon horns:1.3), curved horns"
          },
          {
            "id": "small",
            "label": "小巧恶魔角",
            "tag": "(small demon horns:1.3), short horns"
          },
          {
            "id": "ram",
            "label": "大山羊盘角",
            "tag": "(ram horns:1.35), curled demon horns"
          },
          {
            "id": "crimson",
            "label": "暗红水晶角",
            "tag": "(red demon horns:1.35), crystalline horns"
          },
          {
            "id": "broken",
            "label": "战损断角",
            "tag": "(broken horn:1.3), asymmetric demon horns"
          },
          {
            "id": "none",
            "label": "无角",
            "tag": ""
          }
        ]
      },
      {
        "key": "wings",
        "label": "翅膀样式",
        "default": "low_small",
        "options": [
          {
            "id": "low_small",
            "label": "腰后小蝙蝠翼",
            "tag": "(small demon wings:1.25), low wings, bat wings"
          },
          {
            "id": "large_bat",
            "label": "大展开恶魔翼",
            "tag": "(large demon wings:1.35), spread bat wings, black wings"
          },
          {
            "id": "bone",
            "label": "骸骨骨翼",
            "tag": "(bone wings:1.35), skeletal demon wings"
          },
          {
            "id": "none",
            "label": "无翼",
            "tag": ""
          }
        ]
      },
      {
        "key": "tail",
        "label": "尾巴样式",
        "default": "pointed",
        "options": [
          {
            "id": "pointed",
            "label": "经典尖尾",
            "tag": "(demon tail:1.3), pointed tail"
          },
          {
            "id": "none",
            "label": "无尾",
            "tag": ""
          }
        ]
      },
      {
        "key": "extra",
        "label": "耳瞳附加",
        "default": "ears",
        "options": [
          {
            "id": "ears",
            "label": "尖耳",
            "tag": "pointy ears"
          },
          {
            "id": "heart_eyes",
            "label": "尖耳 + 爱心瞳",
            "tag": "pointy ears, (heart-shaped pupils:1.25)"
          },
          {
            "id": "none",
            "label": "常规耳眼",
            "tag": ""
          }
        ]
      }
    ]
  },
  "sp_fox": {
    "kind": "species",
    "groups": [
      {
        "key": "ears",
        "label": "耳态",
        "default": "alert",
        "options": [
          {
            "id": "alert",
            "label": "警觉竖耳",
            "tag": "(fox ears:1.3), animal ears"
          },
          {
            "id": "droopy",
            "label": "害羞垂耳",
            "tag": "(fox ears:1.3), animal ears, droopy ears, shy"
          },
          {
            "id": "fluffy",
            "label": "超大毛绒耳",
            "tag": "(large fluffy fox ears:1.35), animal ears"
          }
        ]
      },
      {
        "key": "tail",
        "label": "尾巴数量与形态",
        "default": "single",
        "options": [
          {
            "id": "single",
            "label": "蓬松单尾",
            "tag": "(fox tail:1.3), fluffy tail"
          },
          {
            "id": "huge",
            "label": "超大蓬松尾",
            "tag": "(huge fluffy fox tail:1.35), thick tail"
          },
          {
            "id": "nine",
            "label": "九尾天狐",
            "tag": "(multiple tails:1.35), (nine tails:1.35), fluffy fox tails"
          },
          {
            "id": "none",
            "label": "无尾",
            "tag": ""
          }
        ]
      },
      {
        "key": "color",
        "label": "毛色策略",
        "default": "match",
        "options": [
          {
            "id": "match",
            "label": "随发色",
            "tag": ""
          },
          {
            "id": "white",
            "label": "纯白绒毛",
            "tag": "white animal ears, white tail"
          },
          {
            "id": "black",
            "label": "暗黑绒毛",
            "tag": "black animal ears, black tail"
          },
          {
            "id": "crimson",
            "label": "绯红赤狐",
            "tag": "red animal ears, red fox tail"
          }
        ]
      }
    ]
  },
  "sp_cat": {
    "kind": "species",
    "groups": [
      {
        "key": "ears",
        "label": "耳态",
        "default": "alert",
        "options": [
          {
            "id": "alert",
            "label": "灵动竖耳",
            "tag": "(cat ears:1.3), animal ears"
          },
          {
            "id": "airplane",
            "label": "害羞飞机耳",
            "tag": "(cat ears:1.3), animal ears, flattened ears, shy"
          },
          {
            "id": "bell",
            "label": "猫耳 + 铃铛项圈",
            "tag": "(cat ears:1.3), animal ears, bell choker"
          }
        ]
      },
      {
        "key": "tail",
        "label": "尾巴形态",
        "default": "slender",
        "options": [
          {
            "id": "slender",
            "label": "细长猫尾",
            "tag": "(cat tail:1.25)"
          },
          {
            "id": "fluffy",
            "label": "长毛蓬松尾",
            "tag": "(fluffy cat tail:1.3)"
          },
          {
            "id": "curled",
            "label": "翘起卷尾",
            "tag": "(cat tail:1.3), curled tail"
          },
          {
            "id": "none",
            "label": "无尾",
            "tag": ""
          }
        ]
      },
      {
        "key": "color",
        "label": "毛色策略",
        "default": "match",
        "options": [
          {
            "id": "match",
            "label": "随发色",
            "tag": ""
          },
          {
            "id": "black",
            "label": "纯黑猫耳尾",
            "tag": "black cat ears, black cat tail"
          },
          {
            "id": "white",
            "label": "纯白猫耳尾",
            "tag": "white cat ears, white cat tail"
          }
        ]
      }
    ]
  },
  "sp_wolf": {
    "kind": "species",
    "groups": [
      {
        "key": "ears",
        "label": "耳态",
        "default": "alert",
        "options": [
          {
            "id": "alert",
            "label": "锐利竖耳",
            "tag": "(wolf ears:1.3), animal ears"
          },
          {
            "id": "droopy",
            "label": "低垂委屈耳",
            "tag": "(wolf ears:1.3), animal ears, droopy ears"
          }
        ]
      },
      {
        "key": "tail",
        "label": "狼尾形态",
        "default": "bushy",
        "options": [
          {
            "id": "bushy",
            "label": "厚实狼尾",
            "tag": "(wolf tail:1.3), bushy tail"
          },
          {
            "id": "huge",
            "label": "超大蓬松狼尾",
            "tag": "(huge wolf tail:1.35), fluffy tail"
          },
          {
            "id": "none",
            "label": "无尾",
            "tag": ""
          }
        ]
      },
      {
        "key": "color",
        "label": "毛色策略",
        "default": "match",
        "options": [
          {
            "id": "match",
            "label": "随发色",
            "tag": ""
          },
          {
            "id": "silver",
            "label": "银灰狼毛",
            "tag": "grey wolf ears, silver wolf tail"
          },
          {
            "id": "black",
            "label": "暗黑狼毛",
            "tag": "black wolf ears, black wolf tail"
          }
        ]
      }
    ]
  },
  "sp_rabbit": {
    "kind": "species",
    "groups": [
      {
        "key": "ears",
        "label": "兔耳形态",
        "default": "upright",
        "options": [
          {
            "id": "upright",
            "label": "高竖长兔耳",
            "tag": "(rabbit ears:1.3), upright animal ears"
          },
          {
            "id": "lop",
            "label": "垂耳兔",
            "tag": "(lop ears:1.35), droopy rabbit ears, animal ears"
          },
          {
            "id": "bent",
            "label": "单耳微折",
            "tag": "(rabbit ears:1.3), one ear bent, animal ears"
          }
        ]
      },
      {
        "key": "tail",
        "label": "兔尾",
        "default": "puff",
        "options": [
          {
            "id": "puff",
            "label": "圆球绒尾",
            "tag": "(rabbit tail:1.25), fluffy tail"
          },
          {
            "id": "none",
            "label": "无尾",
            "tag": ""
          }
        ]
      },
      {
        "key": "color",
        "label": "毛色策略",
        "default": "match",
        "options": [
          {
            "id": "match",
            "label": "随发色",
            "tag": ""
          },
          {
            "id": "white",
            "label": "纯白兔耳",
            "tag": "white rabbit ears"
          },
          {
            "id": "black",
            "label": "纯黑兔耳",
            "tag": "black rabbit ears"
          }
        ]
      }
    ]
  },
  "sp_angel": {
    "kind": "species",
    "groups": [
      {
        "key": "wings",
        "label": "羽翼形态",
        "default": "spread",
        "options": [
          {
            "id": "spread",
            "label": "大展开白羽翼",
            "tag": "(angel wings:1.3), spread white feathered wings"
          },
          {
            "id": "folded",
            "label": "半垂收拢翼",
            "tag": "(angel wings:1.25), lowered white feathered wings"
          },
          {
            "id": "six",
            "label": "炽天使六翼",
            "tag": "(six wings:1.35), multiple white angel wings, feathered wings"
          },
          {
            "id": "none",
            "label": "无翼",
            "tag": ""
          }
        ]
      },
      {
        "key": "halo",
        "label": "光环样式",
        "default": "gold",
        "options": [
          {
            "id": "gold",
            "label": "经典金光环",
            "tag": "(golden halo:1.25), glowing halo"
          },
          {
            "id": "star",
            "label": "星轨几何光环",
            "tag": "(starry halo:1.3), intricate geometric golden halo"
          },
          {
            "id": "none",
            "label": "无光环",
            "tag": ""
          }
        ]
      }
    ]
  },
  "sp_fallen": {
    "kind": "species",
    "groups": [
      {
        "key": "wings",
        "label": "暗黑羽翼",
        "default": "spread",
        "options": [
          {
            "id": "spread",
            "label": "大展开黑羽翼",
            "tag": "(black wings:1.3), spread feathered wings"
          },
          {
            "id": "tattered",
            "label": "残破飘羽翼",
            "tag": "(black wings:1.3), tattered feathered wings, falling black feathers"
          },
          {
            "id": "six",
            "label": "堕天六翼",
            "tag": "(six black wings:1.35), multiple feathered wings"
          },
          {
            "id": "none",
            "label": "无翼",
            "tag": ""
          }
        ]
      },
      {
        "key": "halo",
        "label": "暗黑光环",
        "default": "broken",
        "options": [
          {
            "id": "broken",
            "label": "破碎黑环",
            "tag": "(broken dark halo:1.3), cracked black halo"
          },
          {
            "id": "thorn",
            "label": "荆棘光环",
            "tag": "(thorny dark halo:1.3), black halo"
          },
          {
            "id": "none",
            "label": "无光环",
            "tag": ""
          }
        ]
      }
    ]
  },
  "sp_deity": {
    "kind": "species",
    "groups": [
      {
        "key": "halo",
        "label": "神环样式",
        "default": "astrolabe",
        "options": [
          {
            "id": "astrolabe",
            "label": "星象仪星轨环",
            "tag": "(astrolabe halo:1.3), floating golden starlight halo"
          },
          {
            "id": "divine",
            "label": "多重圣光环",
            "tag": "(multiple halos:1.3), radiant glowing halo"
          },
          {
            "id": "crescent",
            "label": "新月星芒环",
            "tag": "(crescent moon halo:1.3), glowing stars"
          }
        ]
      },
      {
        "key": "aura",
        "label": "神性特效",
        "default": "starlight",
        "options": [
          {
            "id": "starlight",
            "label": "浮空星屑光粒子",
            "tag": "floating starlight, ethereal aura"
          },
          {
            "id": "ribbon",
            "label": "浮空神女光带",
            "tag": "floating celestial ribbon, ethereal aura"
          }
        ]
      }
    ]
  },
  "sp_dragon": {
    "kind": "species",
    "groups": [
      {
        "key": "horns",
        "label": "龙角样式",
        "default": "curved",
        "options": [
          {
            "id": "curved",
            "label": "锐利弯龙角",
            "tag": "(dragon horns:1.3), curved horns"
          },
          {
            "id": "antler",
            "label": "珊瑚分叉龙角",
            "tag": "(dragon horns:1.35), branched antler-like horns"
          },
          {
            "id": "crystal",
            "label": "晶体发光龙角",
            "tag": "(glowing dragon horns:1.35), crystal horns"
          }
        ]
      },
      {
        "key": "tail",
        "label": "龙尾",
        "default": "slender",
        "options": [
          {
            "id": "slender",
            "label": "修长龙尾",
            "tag": "(dragon tail:1.3)"
          },
          {
            "id": "thick",
            "label": "粗壮鳞片龙尾",
            "tag": "(thick dragon tail:1.35), scaly tail"
          },
          {
            "id": "none",
            "label": "无尾",
            "tag": ""
          }
        ]
      },
      {
        "key": "wings",
        "label": "龙翼",
        "default": "none",
        "options": [
          {
            "id": "none",
            "label": "无翼",
            "tag": ""
          },
          {
            "id": "pair",
            "label": "展开龙翼",
            "tag": "(dragon wings:1.3), leathery wings"
          }
        ]
      }
    ]
  },
  "sp_elf": {
    "kind": "species",
    "groups": [
      {
        "key": "ears",
        "label": "精灵耳型",
        "default": "long",
        "options": [
          {
            "id": "long",
            "label": "修长精灵耳",
            "tag": "(long pointy ears:1.35), elf"
          },
          {
            "id": "short",
            "label": "精致短尖耳",
            "tag": "(pointy ears:1.3), half-elf"
          },
          {
            "id": "jewelry",
            "label": "长耳 + 精灵耳骨饰",
            "tag": "(long pointy ears:1.35), elf, ear cuff, gold ear jewelry"
          }
        ]
      }
    ]
  },
  "sp_vampire": {
    "kind": "species",
    "groups": [
      {
        "key": "traits",
        "label": "血族特征",
        "default": "classic",
        "options": [
          {
            "id": "classic",
            "label": "尖牙 + 尖耳",
            "tag": "(fangs:1.25), pointy ears, pale skin"
          },
          {
            "id": "crimson",
            "label": "尖牙 + 绯红魅瞳",
            "tag": "(fangs:1.3), pointy ears, glowing red eyes, pale skin"
          },
          {
            "id": "bats",
            "label": "尖牙 + 暗夜蝙蝠群",
            "tag": "(fangs:1.25), pointy ears, pale skin, bats flying in background"
          }
        ]
      }
    ]
  },
  "hand_hold_prop": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "prop",
        "label": "持物道具",
        "default": "book",
        "options": [
          {
            "id": "book",
            "label": "📖 精装古籍",
            "core": [
              "holding antique hardcover book",
              "open book"
            ],
            "extra": "detailed pages"
          },
          {
            "id": "teacup",
            "label": "☕ 红茶杯",
            "core": [
              "holding porcelain teacup",
              "holding saucer"
            ],
            "extra": "delicate fingers"
          },
          {
            "id": "lantern",
            "label": "🏮 复古提灯",
            "core": [
              "holding vintage lantern",
              "glowing lantern"
            ],
            "extra": "warm lantern light"
          },
          {
            "id": "umbrella",
            "label": "☂️ 透明/蕾丝伞",
            "core": [
              "holding umbrella",
              "transparent umbrella"
            ],
            "extra": ""
          },
          {
            "id": "phone",
            "label": "📱 智能手机",
            "core": [
              "holding smartphone",
              "holding phone"
            ],
            "extra": ""
          },
          {
            "id": "staff",
            "label": "🪄 星仪魔导杖",
            "core": [
              "holding magic staff",
              "ornate brass armillary staff"
            ],
            "extra": ""
          },
          {
            "id": "fan",
            "label": "🪭 古典折扇",
            "core": [
              "holding folding fan"
            ],
            "extra": "partially covering face"
          },
          {
            "id": "rose",
            "label": "🌹 单支玫瑰",
            "core": [
              "holding red rose",
              "holding flower"
            ],
            "extra": "delicate fingers on stem"
          }
        ]
      },
      {
        "key": "grip",
        "label": "握持方式",
        "default": "one",
        "options": [
          {
            "id": "one",
            "label": "单手持握",
            "core": [],
            "extra": "one hand holding"
          },
          {
            "id": "two",
            "label": "双手捧持",
            "core": [
              "holding with both hands"
            ],
            "extra": ""
          }
        ]
      }
    ]
  },
  "hand_peace_sign": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "比耶变体",
        "default": "single",
        "options": [
          {
            "id": "single",
            "label": "单手比耶",
            "core": [
              "peace sign",
              "v"
            ],
            "extra": "hand up, fingers spread"
          },
          {
            "id": "double",
            "label": "双手比耶",
            "core": [
              "double v",
              "peace sign"
            ],
            "extra": "both hands raised, playful gesture"
          },
          {
            "id": "cheek",
            "label": "贴脸比耶",
            "core": [
              "peace sign near cheek",
              "v"
            ],
            "extra": "hand near face, cute gesture"
          },
          {
            "id": "sideways",
            "label": "横向眼旁比耶",
            "core": [
              "horizontal v",
              "peace sign near eye"
            ],
            "extra": "cool playful gesture"
          }
        ]
      }
    ]
  },
  "hand_double_chin": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "托腮方式",
        "default": "both",
        "options": [
          {
            "id": "both",
            "label": "双手捧脸托腮",
            "core": [
              "head rest",
              "resting chin on both hands"
            ],
            "extra": "hands on own cheeks, cupped hands"
          },
          {
            "id": "single",
            "label": "单手优雅托腮",
            "core": [
              "chin rest",
              "resting chin on one hand"
            ],
            "extra": "thoughtful gesture"
          },
          {
            "id": "cheeks",
            "label": "双手轻捧脸颊",
            "core": [
              "hands on own cheeks",
              "cupping own face"
            ],
            "extra": "cute gesture"
          }
        ]
      }
    ]
  },
  "hand_hair_tuck": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "撩发方式",
        "default": "ear",
        "options": [
          {
            "id": "ear",
            "label": "撩耳后碎发",
            "core": [
              "hair tucking",
              "tucking hair behind ear"
            ],
            "extra": "hand near ear, delicate fingers"
          },
          {
            "id": "lift",
            "label": "双手拨拢长发",
            "core": [
              "hands in own hair",
              "lifting own hair"
            ],
            "extra": "flowing hair"
          },
          {
            "id": "twirl",
            "label": "指尖绕发丝",
            "core": [
              "twirling hair",
              "playing with own hair"
            ],
            "extra": "delicate fingers"
          }
        ]
      }
    ]
  },
  "hand_finger_mouth": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "唇边动作",
        "default": "shush",
        "options": [
          {
            "id": "shush",
            "label": "食指抵唇·嘘",
            "core": [
              "finger to mouth",
              "shushing"
            ],
            "extra": "index finger on lips, delicate fingers"
          },
          {
            "id": "bite",
            "label": "轻咬指尖",
            "core": [
              "biting own finger",
              "finger in mouth"
            ],
            "extra": "parted lips, seductive gaze"
          },
          {
            "id": "lip",
            "label": "指尖轻触下唇",
            "core": [
              "finger on lower lip",
              "finger to mouth"
            ],
            "extra": "parted lips"
          }
        ]
      }
    ]
  },
  "hand_heart": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "比心样式",
        "default": "hands",
        "options": [
          {
            "id": "hands",
            "label": "双手胸前比心",
            "core": [
              "heart hands",
              "forming a heart with hands"
            ],
            "extra": "hands up near chest"
          },
          {
            "id": "finger",
            "label": "单手手指比心",
            "core": [
              "finger heart",
              "hand up"
            ],
            "extra": "cute gesture"
          },
          {
            "id": "cheek",
            "label": "贴脸半心",
            "core": [
              "heart hands near cheek",
              "hand near face"
            ],
            "extra": "cute gesture"
          }
        ]
      }
    ]
  },
  "hand_skirt_hold": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "提裙幅度",
        "default": "gentle",
        "options": [
          {
            "id": "gentle",
            "label": "优雅轻提裙摆",
            "core": [
              "skirt hold",
              "holding own skirt"
            ],
            "extra": "fingers pinching skirt hem, elegant gesture"
          },
          {
            "id": "curtsy",
            "label": "提裙屈膝行礼",
            "core": [
              "skirt hold",
              "curtsy"
            ],
            "extra": "holding own skirt, elegant posture"
          },
          {
            "id": "high",
            "label": "高提裙摆展腿",
            "core": [
              "lifting own skirt",
              "skirt lift"
            ],
            "extra": "holding skirt hem high"
          },
          {
            "id": "one_hand_skirt",
            "label": "单手轻提一侧裙摆",
            "core": [
              "skirt hold",
              "one hand"
            ],
            "extra": "lifting one side of skirt, single hand, graceful"
          }
        ]
      }
    ]
  },
  "acc_black_pantyhose": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "星屑黑丝样式",
        "default": "stardust",
        "options": [
          {
            "id": "stardust",
            "label": "星屑半透黑丝（默认）",
            "tag": "sheer charcoal-black pantyhose subtly flecked with tiny golden stardust specks, sheer legwear"
          },
          {
            "id": "ultra_sheer",
            "label": "超薄透肉微闪黑丝",
            "tag": "(sheer black pantyhose:1.35), ultra sheer tights, subtle golden shimmer"
          },
          {
            "id": "glossy_star",
            "label": "油亮反光星屑黑丝",
            "tag": "(glossy black pantyhose:1.35), shiny sheer pantyhose, tiny golden stardust specks"
          },
          {
            "id": "lace_waist",
            "label": "蕾丝花边腰头黑丝",
            "tag": "(sheer black pantyhose:1.3), lace-trimmed pantyhose waistband, sheer legwear"
          }
        ]
      }
    ]
  },
  "acc_garter_strap": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "腿环样式",
        "default": "single_lace",
        "options": [
          {
            "id": "single_lace",
            "label": "单侧黑蕾丝腿环",
            "tag": "(thigh strap:1.3), single thigh strap, black lace garter strap"
          },
          {
            "id": "double_lace",
            "label": "双侧对称蕾丝腿环",
            "tag": "(thigh straps:1.35), matching black lace garter straps on both thighs"
          },
          {
            "id": "leather_ring",
            "label": "暗黑皮革 O 环腿环",
            "tag": "(leather thigh strap:1.35), metal o-ring garter, punk thigh harness"
          },
          {
            "id": "heart_bell",
            "label": "爱心 / 铃铛丝带腿环",
            "tag": "(thigh strap:1.35), heart buckle garter, small ribbon bow, lace garter"
          }
        ]
      }
    ]
  },
  "acc_choker": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "颈环款式",
        "default": "star_velvet",
        "options": [
          {
            "id": "star_velvet",
            "label": "星轨丝绒金星颈环（默认）",
            "tag": "midnight-navy velvet ribbon choker with tiny gold 8-pointed star charm and pearl drop"
          },
          {
            "id": "black_lace",
            "label": "暗黑哥特蕾丝颈环",
            "tag": "(black lace choker:1.35), gothic choker, hanging jewel charm"
          },
          {
            "id": "leather_o",
            "label": "黑皮细带金属 O 环颈环",
            "tag": "(black leather choker:1.35), o-ring choker, silver metal ring"
          },
          {
            "id": "pearl_ribbon",
            "label": "珍珠丝带优雅颈链",
            "tag": "(pearl choker:1.3), satin ribbon choker, elegant jewelry"
          },
          {
            "id": "bell_cat",
            "label": "丝绒小金铃铛颈环",
            "tag": "(bell choker:1.35), black velvet ribbon choker, golden bell"
          }
        ]
      }
    ]
  },
  "acc_earrings_studio": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "① 耳环 / 耳坠款式",
        "default": "star_moon",
        "options": [
          {
            "id": "star_moon",
            "label": "星月不对称垂坠耳环",
            "tag": "(drop earrings:1.3), (crescent and star earrings:1.35), asymmetric dangling earrings"
          },
          {
            "id": "pearl_drop",
            "label": "水滴珍珠长耳坠",
            "tag": "(pearl earrings:1.35), (drop earrings:1.3), teardrop pearl jewelry"
          },
          {
            "id": "tassel_chain",
            "label": "长链流苏金属耳坠",
            "tag": "(tassel earrings:1.35), long chain drop earrings, delicate dangling jewelry"
          },
          {
            "id": "hoop",
            "label": "精致圆环 / 大圈耳环",
            "tag": "(hoop earrings:1.35), large hoop earrings, stylish jewelry"
          },
          {
            "id": "ear_cuff",
            "label": "多耳洞银环 + 精灵耳骨夹",
            "tag": "(ear cuff:1.35), multiple ear piercings, small hoop earrings"
          },
          {
            "id": "heart_gem",
            "label": "爱心宝石吊坠耳环",
            "tag": "(heart earrings:1.35), gemstone drop earrings, dangling jewelry"
          }
        ]
      },
      {
        "key": "material",
        "label": "② 材质与配色",
        "default": "gold",
        "options": [
          {
            "id": "gold",
            "label": "鎏金光泽",
            "tag": "gold jewelry, golden trim"
          },
          {
            "id": "silver",
            "label": "冷银星芒",
            "tag": "silver jewelry, metallic sheen"
          },
          {
            "id": "obsidian",
            "label": "暗黑曜石",
            "tag": "black jewelry, dark gothic accents"
          },
          {
            "id": "crimson",
            "label": "绯红宝石",
            "tag": "red gemstone, ruby accents, gold trim"
          },
          {
            "id": "sapphire",
            "label": "午夜蓝宝石",
            "tag": "blue sapphire gemstone, gold trim"
          }
        ]
      }
    ]
  },
  "acc_star_hairpin_ribbon": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "发饰款式",
        "default": "star_ribbon",
        "options": [
          {
            "id": "star_ribbon",
            "label": "星芒发卡 + 丝绒发带（默认）",
            "tag": "sculpted antique-gold 5-pointed star hair clip, midnight-navy velvet ribbon hair bow with pearl drop and gold star aglets"
          },
          {
            "id": "black_bow",
            "label": "暗黑蕾丝大蝴蝶结",
            "tag": "(black hair bow:1.3), lace hair ribbon, elegant hair ornament"
          },
          {
            "id": "gothic_headband",
            "label": "哥特黑蕾丝花边发箍",
            "tag": "(black lace headband:1.35), gothic hairband, frilled headband"
          },
          {
            "id": "pearl_clips",
            "label": "精致珍珠一字发夹",
            "tag": "(pearl hairpins:1.3), delicate hair clips, pearl hair ornament"
          },
          {
            "id": "mini_crown",
            "label": "暗黑小皇冠 / 荆棘发饰",
            "tag": "(mini crown:1.35), dark gothic hair ornament, silver filigree"
          }
        ]
      }
    ]
  },
  "acc_glasses": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "眼镜款式与佩戴态",
        "default": "semi_rimless",
        "options": [
          {
            "id": "semi_rimless",
            "label": "知性细框半框眼镜",
            "tag": "(semi-rimless eyewear:1.3), glasses, thin frame"
          },
          {
            "id": "gold_round",
            "label": "文艺金丝圆框眼镜",
            "tag": "(round eyewear:1.3), gold wire-frame glasses, thin metal frame"
          },
          {
            "id": "red_frame",
            "label": "魅惑酒红细框眼镜",
            "tag": "(red-framed eyewear:1.35), stylish glasses"
          },
          {
            "id": "over_rim",
            "label": "眼镜微滑鼻梁（抬眸挑逗）",
            "tag": "(glasses:1.3), (looking over eyewear:1.35), eyewear on nose, seductive gaze"
          },
          {
            "id": "sunglasses",
            "label": "暗黑酷飒墨镜",
            "tag": "(sunglasses:1.35), tinted eyewear, stylish shades"
          }
        ]
      }
    ]
  },
  "acc_sheer_black_pantyhose_pure": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "黑丝质感与样式",
        "default": "sheer",
        "options": [
          {
            "id": "sheer",
            "label": "超薄透肉黑丝",
            "tag": "(sheer black pantyhose:1.3), translucent black tights, sheer legwear"
          },
          {
            "id": "glossy",
            "label": "油亮水光反光黑丝",
            "tag": "(glossy black pantyhose:1.35), shiny pantyhose, sheer black tights"
          },
          {
            "id": "seamed",
            "label": "后缝黑线法式黑丝",
            "tag": "(seamed legwear:1.3), sheer black pantyhose, back seam"
          }
        ]
      }
    ]
  },
  "acc_white_pantyhose": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "白丝质感与样式",
        "default": "sheer",
        "options": [
          {
            "id": "sheer",
            "label": "奶白微透连裤袜",
            "tag": "(white pantyhose:1.3), sheer white tights, legwear"
          },
          {
            "id": "opaque",
            "label": "纯白哑光细腻裤袜",
            "tag": "(white pantyhose:1.3), opaque white tights, smooth legwear"
          }
        ]
      }
    ]
  },
  "acc_gloves_opera": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "长手套材质与色系",
        "default": "black_satin",
        "options": [
          {
            "id": "black_satin",
            "label": "暗黑缎面礼服长手套",
            "tag": "(black elbow gloves:1.3), satin opera gloves, long gloves"
          },
          {
            "id": "black_latex",
            "label": "高光漆皮 / 胶衣长手套",
            "tag": "(black latex gloves:1.35), glossy elbow gloves, shiny long gloves"
          },
          {
            "id": "black_sheer",
            "label": "半透黑纱过肘长手套",
            "tag": "(sheer black gloves:1.35), translucent elbow gloves, opera gloves"
          },
          {
            "id": "white_satin",
            "label": "洁白缎面礼服长手套",
            "tag": "(white elbow gloves:1.3), satin opera gloves, long gloves"
          }
        ]
      }
    ]
  },
  "acc_gloves_lace_fingerless": {
    "kind": "species",
    "groups": [
      {
        "key": "style",
        "label": "露指 / 蕾丝手套样式",
        "default": "black_lace",
        "options": [
          {
            "id": "black_lace",
            "label": "黑蕾丝露指长手套",
            "tag": "(black fingerless gloves:1.3), lace gloves, gothic gloves, ribbon trim"
          },
          {
            "id": "white_lace",
            "label": "纯白蕾丝短款手套",
            "tag": "(white lace gloves:1.3), short gloves, delicate lace trim"
          },
          {
            "id": "bridal_loop",
            "label": "勾指半透蕾丝新娘手套",
            "tag": "(bridal gauntlets:1.3), sheer lace fingerless gloves, ribbon loop"
          },
          {
            "id": "leather_half",
            "label": "机能暗黑露指皮手套",
            "tag": "(black leather fingerless gloves:1.3), cool stylish gloves"
          }
        ]
      }
    ]
  },
  "acc_wet_state": {
    "kind": "species",
    "groups": [
      {
        "key": "level",
        "label": "湿身程度",
        "default": "light",
        "options": [
          {
            "id": "light",
            "label": "微湿水珠贴肤",
            "tag": "(wet clothes:1.25), water droplets on skin, translucent when wet"
          },
          {
            "id": "soaked",
            "label": "彻底湿透半透明",
            "tag": "(wet:1.3), (wet clothes:1.35), water droplets, (see-through:1.3), translucent clothes"
          },
          {
            "id": "rain",
            "label": "淋雨湿发贴脸",
            "tag": "(wet:1.25), wet hair strands clinging to skin, water droplets on skin"
          }
        ]
      }
    ]
  },
  "state_sweat_glossy": {
    "kind": "species",
    "groups": [
      {
        "key": "level",
        "label": "汗水与肌感",
        "default": "sweat",
        "options": [
          {
            "id": "sweat",
            "label": "微汗珠 + 通透肌",
            "tag": "(sweat:1.25), sweatdrop, glistening skin"
          },
          {
            "id": "oiled",
            "label": "油润水光高光肌",
            "tag": "(shiny skin:1.3), (glossy skin:1.3), oiled skin, sweat"
          },
          {
            "id": "heavy",
            "label": "大汗淋漓 + 潮红微喘",
            "tag": "(sweat:1.35), glistening wet skin, heavy breathing, blush"
          }
        ]
      }
    ]
  },
  "state_lipstick_makeup": {
    "kind": "species",
    "groups": [
      {
        "key": "color",
        "label": "口红色号",
        "default": "black",
        "options": [
          {
            "id": "black",
            "label": "暗黑哥特黑唇",
            "tag": "(black lipstick:1.3), dark makeup"
          },
          {
            "id": "crimson",
            "label": "魅惑正红唇妆",
            "tag": "(red lipstick:1.25), glossy lips, makeup"
          },
          {
            "id": "gloss",
            "label": "水光粉嫩果冻唇",
            "tag": "(lip gloss:1.25), glossy pink lips, subtle makeup"
          }
        ]
      }
    ]
  },
  "state_nail_polish": {
    "kind": "species",
    "groups": [
      {
        "key": "color",
        "label": "美甲色系",
        "default": "black",
        "options": [
          {
            "id": "black",
            "label": "暗黑美甲",
            "tag": "(black nail polish:1.25), manicured nails"
          },
          {
            "id": "red",
            "label": "绯红美甲",
            "tag": "(red nail polish:1.25), manicured nails"
          },
          {
            "id": "starry",
            "label": "深蓝鎏金星夜甲",
            "tag": "(blue nail polish:1.25), glittery nails, manicured nails"
          }
        ]
      }
    ]
  },
  "state_piercing": {
    "kind": "species",
    "groups": [
      {
        "key": "part",
        "label": "穿环部位",
        "default": "navel",
        "options": [
          {
            "id": "navel",
            "label": "脐环（需露腹）",
            "tag": "(navel piercing:1.3), belly button piercing"
          },
          {
            "id": "ear",
            "label": "多耳洞 / 银环耳骨钉",
            "tag": "(ear piercing:1.25), multiple ear piercings, ear cuff"
          },
          {
            "id": "lip",
            "label": "唇环 / 舌钉",
            "tag": "(lip piercing:1.3), piercing"
          }
        ]
      }
    ]
  },
  "state_floral_tattoo": {
    "kind": "species",
    "groups": [
      {
        "key": "part",
        "label": "花纹覆盖部位",
        "default": "chest_stomach",
        "options": [
          {
            "id": "chest_stomach",
            "label": "胸口与腰腹",
            "tag": "(flower tattoo:1.35), chest tattoo, stomach tattoo"
          },
          {
            "id": "arm_shoulder",
            "label": "肩头与手臂",
            "tag": "(flower tattoo:1.35), shoulder tattoo, arm tattoo"
          },
          {
            "id": "full",
            "label": "胸腹 + 手臂大面积",
            "tag": "(flower tattoo:1.4), breast tattoo, chest tattoo, stomach tattoo, arm tattoo"
          }
        ]
      },
      {
        "key": "reveal",
        "label": "服饰遮挡显露方式",
        "default": "direct",
        "options": [
          {
            "id": "direct",
            "label": "常规裸露直显",
            "tag": ""
          },
          {
            "id": "glow_through",
            "label": "✨ 隔衣荧光透出",
            "tag": "(glowing tattoo:1.35), (glowing through clothes:1.35), (light shining through clothes:1.3)"
          },
          {
            "id": "sheer_clothes",
            "label": "🌫️ 薄纱/半透衣料隐现",
            "tag": "(tattoo visible through clothes:1.35), (see-through clothes:1.3), translucent fabric"
          },
          {
            "id": "sheer_hose",
            "label": "🕸️ 透黑丝/透纱隐现",
            "tag": "(tattoo visible through pantyhose:1.35), (tattoo visible through clothes:1.3), sheer fabric"
          },
          {
            "id": "cutout",
            "label": "✂️ 胸口/肩部开窗微露",
            "tag": "(chest cutout:1.25), (off shoulder:1.2)"
          }
        ]
      }
    ]
  },
  "hand_double_v": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "双手 / 单手比耶",
        "default": "double_v",
        "options": [
          {
            "id": "double_v",
            "label": "双手比耶 (Double V)",
            "core": [
              "double v",
              "peace sign"
            ],
            "extra": "both hands raised, playful hand gesture"
          },
          {
            "id": "single_v",
            "label": "单手比耶",
            "core": [
              "peace sign",
              "v",
              "hand up"
            ],
            "extra": "one hand raised, single hand"
          },
          {
            "id": "single_cheek_v",
            "label": "单手贴脸横比耶",
            "core": [
              "v over eye",
              "peace sign"
            ],
            "extra": "one hand near face, single hand"
          }
        ]
      }
    ]
  },
  "hand_arms_behind": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "双手 / 单手背身",
        "default": "both_behind",
        "options": [
          {
            "id": "both_behind",
            "label": "双手背在身后",
            "core": [
              "arms behind back",
              "hands behind back"
            ],
            "extra": "poised posture"
          },
          {
            "id": "one_behind",
            "label": "单手背在身后",
            "core": [
              "arm behind back",
              "one hand behind back"
            ],
            "extra": "single hand behind back, relaxed posture"
          }
        ]
      }
    ]
  },
  "hand_clasp_chest": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "双手 / 单手扶胸",
        "default": "both_clasp",
        "options": [
          {
            "id": "both_clasp",
            "label": "双手交叠胸前 / 祈愿",
            "core": [
              "hands clasped",
              "hand on own chest"
            ],
            "extra": "praying hands, tender gesture"
          },
          {
            "id": "one_chest",
            "label": "单手轻按胸口",
            "core": [
              "hand on own chest",
              "one hand on chest"
            ],
            "extra": "single hand, gentle gesture"
          }
        ]
      }
    ]
  },
  "hand_on_hip": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "单手 / 双手叉腰",
        "default": "one_hip",
        "options": [
          {
            "id": "one_hip",
            "label": "单手叉腰",
            "core": [
              "hand on hip"
            ],
            "extra": "one hand on hip, confident posture"
          },
          {
            "id": "both_hips",
            "label": "双手叉腰 (Akimbo)",
            "core": [
              "hands on hips",
              "akimbo"
            ],
            "extra": "both hands on hips, confident"
          }
        ]
      }
    ]
  },
  "hand_reach_viewer": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "单手 / 双手伸向镜头",
        "default": "one_reach",
        "options": [
          {
            "id": "one_reach",
            "label": "单手向镜头伸出邀请",
            "core": [
              "reaching towards viewer",
              "outstretched hand"
            ],
            "extra": "one outstretched hand, open hand, foreshortening"
          },
          {
            "id": "both_reach",
            "label": "双手向镜头张开伸出",
            "core": [
              "reaching towards viewer",
              "outstretched arms"
            ],
            "extra": "both hands outstretched, open hands, foreshortening"
          }
        ]
      }
    ]
  },
  "hand_waving": {
    "kind": "hand",
    "supportWeight": true,
    "groups": [
      {
        "key": "style",
        "label": "单手 / 双手挥手",
        "default": "one_wave",
        "options": [
          {
            "id": "one_wave",
            "label": "单手挥手打招呼",
            "core": [
              "waving",
              "hand up"
            ],
            "extra": "one hand raised, open palm, greeting gesture"
          },
          {
            "id": "both_wave",
            "label": "双手高举挥手",
            "core": [
              "waving",
              "both hands up"
            ],
            "extra": "arms up, cheerful greeting"
          }
        ]
      }
    ]
  }
};

function getModSubSchema(itemId, catId) {
  if (STUDIO_MOD_SUBS[itemId]) return STUDIO_MOD_SUBS[itemId];
  if (catId === "14_hand_gestures") {
    return { kind: "hand", supportWeight: true, groups: [] };
  }
  return null;
}

function _reweightTagString(tagStr, targetW) {
  const w = Number(targetW) || 1.35;
  const wStr = String(Math.round(w * 100) / 100);
  const wSec = String(Math.round(Math.max(1.1, w - 0.1) * 100) / 100);
  let idx = 0;
  return String(tagStr || "").split(",").map(s => s.trim()).filter(Boolean).map(tok => {
    const m = tok.match(/^\(\s*(.+?)\s*:\s*([\d.]+)\s*\)$/);
    if (m) {
      const useW = idx === 0 ? wStr : wSec;
      idx += 1;
      return `(${m[1]}:${useW})`;
    }
    return tok;
  }).join(", ");
}

function buildCustomizedModEntry(baseItem, catId, subOpts) {
  const schema = getModSubSchema(baseItem.id, catId);
  if (!schema) {
    return { catId, name: baseItem.name, tags: baseItem.tags || baseItem.tag || "" };
  }
  const opts = { ...(subOpts || {}) };
  const chosenLabels = [];
  const tagsParts = [];

  if (schema.kind === "species") {
    (schema.groups || []).forEach(g => {
      const val = opts[g.key] || g.default;
      const picked = g.options.find(o => o.id === val) || g.options[0];
      if (!picked) return;
      opts[g.key] = picked.id;
      if (picked.tag) tagsParts.push(picked.tag);
      if (picked.id !== g.default) chosenLabels.push(picked.label);
    });
    const cleanBase = String(baseItem.name || "").replace(/\s*\[.*\]$/, "");
    const name = chosenLabels.length ? `${cleanBase} [${chosenLabels.join("·")}]` : cleanBase;
    return {
      catId,
      name,
      tags: tagsParts.join(", ") || (baseItem.tags || baseItem.tag || ""),
      subOpts: opts,
      baseName: cleanBase,
    };
  }

  // Hand gestures: support variant groups + weight tier
  const wVal = parseFloat(opts.weight || "1.35") || 1.35;
  opts.weight = String(wVal);
  const wCore = String(Math.round(wVal * 100) / 100);
  const wSub = String(Math.round(Math.max(1.1, wVal - 0.08) * 100) / 100);

  if (schema.groups && schema.groups.length) {
    const coreToks = [];
    const extraToks = [];
    schema.groups.forEach(g => {
      const val = opts[g.key] || g.default;
      const picked = g.options.find(o => o.id === val) || g.options[0];
      if (!picked) return;
      opts[g.key] = picked.id;
      (picked.core || []).forEach(ct => coreToks.push(ct));
      if (picked.extra) extraToks.push(picked.extra);
      if (picked.id !== g.default || g.key === "prop") chosenLabels.push(picked.label.replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+/, "").trim());
    });
    coreToks.forEach((ct, i) => tagsParts.push(`(${ct}:${i === 0 ? wCore : wSub})`));
    extraToks.forEach(et => tagsParts.push(et));
  } else {
    tagsParts.push(_reweightTagString(baseItem.tags || baseItem.tag || "", wVal));
  }

  if (opts.weight !== "1.35") chosenLabels.push(`w${wCore}`);
  const cleanBase = String(baseItem.name || "").replace(/\s*\[.*\]$/, "");
  const name = chosenLabels.length ? `${cleanBase} [${chosenLabels.join("·")}]` : cleanBase;
  return {
    catId,
    name,
    tags: tagsParts.filter(Boolean).join(", "),
    subOpts: opts,
    baseName: cleanBase,
  };
}

// Built-in SFW modifier combo presets (apply without touching main outfit)
const STUDIO_MODIFIER_COMBOS = [
  {
    id: "combo_starry_gala",
    name: "✨ 鎏金星夜·礼服典藏",
    desc: "胸口鎏金星辰纹 + 星屑黑丝 + 单侧蕾丝腿环 + 细链流苏",
    items: [
      { id: "deco_star_chest_gold", catId: "__DECORATOR__", name: "✨胸口 / 锁骨·星辰 / 六芒星纹身(鎏金微光)", tags: "(chest tattoo:1.2), (star tattoo:1.15), gold, glowing tattoo" },
      { id: "acc_black_pantyhose", catId: "05_袜饰与配饰", name: "星屑半透黑丝连裤袜", tags: "sheer black pantyhose, subtle starry shimmer on tights" },
      { id: "acc_garter_strap", catId: "05_袜饰与配饰", name: "单侧蕾丝腿环", tags: "single thigh strap, lace garter strap" },
      { id: "cut_gold_chains", catId: "__CUTOUT__", name: "细链流苏挂饰", tags: "(delicate hanging metal chains:1.2), ornamental tassels" },
    ],
  },
  {
    id: "combo_cyber_neon",
    name: "⚡ 赛博暗室·冰蓝霓虹",
    desc: "颈侧冰蓝荧光电路纹 + 细链身体链 + 单肩滑落",
    items: [
      { id: "deco_cyber_circuit_neck_ice_blue", catId: "__DECORATOR__", name: "✨颈侧·赛博荧光电路纹(冰蓝荧光)", tags: "(neck tattoo:1.2), (glowing tattoo:1.15), (body markings:1.15), light blue" },
      { id: "deco_body_chain_chest_default", catId: "__DECORATOR__", name: "✨胸口 / 锁骨·细链身体链", tags: "(body chain on chest:1.15)" },
      { id: "cut_off_shoulder", catId: "__CUTOUT__", name: "单肩滑落 / 露肩", tags: "(off shoulder:1.25), strap slip, bare shoulders" },
    ],
  },
  {
    id: "combo_crimson_floral",
    name: "🌸 绯红花语·清透日系",
    desc: "肩头绯红蔷薇纹 + 蕾丝过膝白丝 + 领口微敞",
    items: [
      { id: "deco_flower_shoulder_crimson", catId: "__DECORATOR__", name: "✨肩头·蔷薇 / 花卉纹身(绯红印记)", tags: "(shoulder tattoo:1.2), (flower tattoo:1.15), red" },
      { id: "acc_white_thighhighs", catId: "05_袜饰与配饰", name: "蕾丝边过膝白丝+星扣腿环", tags: "white thighhighs, lace-trimmed legwear, star garter" },
      { id: "cut_loose_collar", catId: "__CUTOUT__", name: "领口微敞", tags: "(unbuttoned collar:1.25), loose neckline, collarbone" },
    ],
  },
  {
    id: "combo_gothic_lace",
    name: "🖤 暗黑哥特·蕾丝夜宴",
    desc: "锁骨暗黑蝴蝶纹 + 黑丝破洞 + 暗黑蕾丝镶边 + 细链流苏",
    items: [
      { id: "deco_butterfly_chest_black", catId: "__DECORATOR__", name: "✨胸口 / 锁骨·蝴蝶纹身(暗黑墨线)", tags: "(chest tattoo:1.2), (butterfly tattoo:1.15), black" },
      { id: "cut_torn_pantyhose", catId: "__CUTOUT__", name: "黑丝破洞", tags: "(torn black pantyhose:1.3), ripped stockings" },
      { id: "cut_lace_trim", catId: "__CUTOUT__", name: "暗黑蕾丝镶边", tags: "(black lace trim:1.2), delicate lace edges" },
      { id: "cut_gold_chains", catId: "__CUTOUT__", name: "细链流苏挂饰", tags: "(delicate hanging metal chains:1.2), ornamental tassels" },
    ],
  },
  {
    id: "combo_fox_fantasy",
    name: "🦊 幻想狐灵·星钻轻古风",
    desc: "狐娘（狐耳+毛绒尾）+ 脸颊星钻贴饰 + 细链流苏",
    items: [
      { id: "sp_fox", catId: "__SPECIES__", name: "🦊 狐娘", tags: "(fox ears:1.25), (fox tail:1.25), fluffy tail, animal ears" },
      { id: "deco_star_gems_cheek_default", catId: "__DECORATOR__", name: "✨脸颊 / 眼下·星钻 / 珍珠贴饰", tags: "(star facial mark, pearl jewelry on face:1.15)" },
      { id: "cut_gold_chains", catId: "__CUTOUT__", name: "细链流苏挂饰", tags: "(delicate hanging metal chains:1.2), ornamental tassels" },
    ],
  },
  {
    id: "combo_rain_battle",
    name: "💧 雨夜战损·电影氛围",
    desc: "衣物破损/战损 + 湿身半透 + 手臂绷带/创可贴",
    items: [
      { id: "cut_torn_clothes", catId: "__CUTOUT__", name: "衣物破损 / 战损", tags: "(torn clothes:1.3), battle damage, tattered hem" },
      { id: "cut_wet_sheer", catId: "__CUTOUT__", name: "湿身半透", tags: "(wet clothes:1.3), see-through wet fabric" },
      { id: "deco_bandaid_arm_default", catId: "__DECORATOR__", name: "✨手臂 / 手腕·创可贴 / 绷带", tags: "(bandaid on arm:1.15)" },
    ],
  },
];

const STUDIO_MODIFIER_CAT_IDS = new Set([
  "__DECORATOR__", "__CUTOUT__", "__SPECIES__", "__EXPR__", "__MALE_FX__", "__INSERTION__",
  "__deco__", "__cutout__", "__species__", "__expr__", "__male_fx__", "__insertion__",
  "11_outerwear", "12_legwear_acc", "12b_gloves_jewelry", "12c_toys_bondage", "13_body_state", "14_hand_gestures", "15_expr_gaze",
  "04_外搭与披肩", "05_袜饰与配饰", "00B_妆纹与体液叠层", "04_丝袜与配饰叠层",
]);

// Dedicated Facial Expression Fine-Tuning Studio (shared by main & secondary character menus)
const STUDIO_EXPR_PRESETS = [
  {
    "id": "disdain",
    "label": "😒 鄙视 / 嫌弃",
    "nsfw": false,
    "cfg": {
      "mood": "disdain",
      "eyes": "narrowed",
      "mouth": "frown",
      "blush": "none",
      "weight": "1.3"
    }
  },
  {
    "id": "dark_face",
    "label": "🌑 黑脸 / 阴沉压迫",
    "nsfw": false,
    "cfg": {
      "mood": "gloom",
      "eyes": "shadow_eyes",
      "mouth": "flat",
      "blush": "shaded",
      "weight": "1.35"
    }
  },
  {
    "id": "yandere",
    "label": "🔪 病娇黑脸微笑",
    "nsfw": false,
    "cfg": {
      "mood": "yandere",
      "eyes": "empty",
      "mouth": "smirk",
      "blush": "shaded",
      "weight": "1.35"
    }
  },
  {
    "id": "shy",
    "label": "😳 害羞微红",
    "nsfw": false,
    "cfg": {
      "mood": "shy",
      "eyes": "averted",
      "mouth": "closed_soft",
      "blush": "blush",
      "weight": "1.25"
    }
  },
  {
    "id": "heavy_flush",
    "label": "🥵 强烈潮红 / 迷离",
    "nsfw": false,
    "cfg": {
      "mood": "sultry",
      "eyes": "half_closed",
      "mouth": "parted",
      "blush": "full_flush",
      "weight": "1.3"
    }
  },
  {
    "id": "tsundere",
    "label": "😤 傲娇鼓嘴",
    "nsfw": false,
    "cfg": {
      "mood": "tsundere",
      "eyes": "averted",
      "mouth": "pout",
      "blush": "blush",
      "weight": "1.3"
    }
  },
  {
    "id": "queen",
    "label": "👑 女王俯视蔑笑",
    "nsfw": false,
    "cfg": {
      "mood": "smug",
      "eyes": "lookdown",
      "mouth": "smirk",
      "blush": "none",
      "weight": "1.3"
    }
  },
  {
    "id": "teary",
    "label": "🥺 委屈含泪咬唇",
    "nsfw": false,
    "cfg": {
      "mood": "teary",
      "eyes": "watery",
      "mouth": "bite_lip",
      "blush": "blush",
      "weight": "1.3"
    }
  },
  {
    "id": "wink",
    "label": "😉 俏皮眨眼 Wink",
    "nsfw": false,
    "cfg": {
      "mood": "cheerful",
      "eyes": "wink",
      "mouth": "smile",
      "blush": "light",
      "weight": "1.25"
    }
  },
  {
    "id": "cool",
    "label": "❄️ 清冷疏离凝视",
    "nsfw": false,
    "cfg": {
      "mood": "cool",
      "eyes": "sharp",
      "mouth": "parted",
      "blush": "none",
      "weight": "1.25"
    }
  }
];

const STUDIO_EXPR_AXES = [
  {
    "key": "mood",
    "label": "① 情绪基调",
    "options": [
      {
        "id": "none",
        "label": "不指定",
        "core": [],
        "extra": ""
      },
      {
        "id": "disdain",
        "label": "鄙视 / 嫌弃",
        "core": [
          "disgusted",
          "contempt"
        ],
        "extra": "disdainful expression, scowl"
      },
      {
        "id": "gloom",
        "label": "黑脸 / 阴沉",
        "core": [
          "shaded face",
          "gloom (expression)"
        ],
        "extra": "menacing aura, serious"
      },
      {
        "id": "yandere",
        "label": "病娇黑化",
        "core": [
          "yandere",
          "shaded face"
        ],
        "extra": "unhinged expression, dark aura"
      },
      {
        "id": "shy",
        "label": "害羞窘迫",
        "core": [
          "shy",
          "embarrassed"
        ],
        "extra": "bashful expression"
      },
      {
        "id": "tsundere",
        "label": "傲娇赌气",
        "core": [
          "annoyed",
          "embarrassed"
        ],
        "extra": "tsundere expression"
      },
      {
        "id": "smug",
        "label": "傲慢 / 坏笑",
        "core": [
          "smug",
          "condescending"
        ],
        "extra": "seductive confidence"
      },
      {
        "id": "cool",
        "label": "清冷疏离",
        "core": [
          "expressionless",
          "calm cool expression"
        ],
        "extra": "aloof gaze"
      },
      {
        "id": "cheerful",
        "label": "明朗俏皮",
        "core": [
          "cheerful expression"
        ],
        "extra": "playful mood"
      },
      {
        "id": "teary",
        "label": "委屈 / 忍耐",
        "core": [
          "tearing up",
          "embarrassed"
        ],
        "extra": "trembling, vulnerable"
      },
      {
        "id": "sultry",
        "label": "迷离挑逗",
        "core": [
          "bedroom eyes",
          "seductive expression"
        ],
        "extra": "heavy breathing"
      }
    ]
  },
  {
    "key": "eyes",
    "label": "② 眼神与视线",
    "options": [
      {
        "id": "default",
        "label": "直视镜头",
        "core": [],
        "extra": "looking at viewer"
      },
      {
        "id": "narrowed",
        "label": "轻蔑眯眼 / 斜瞥",
        "core": [
          "narrowed eyes",
          "sideways glance"
        ],
        "extra": "glaring, looking at viewer"
      },
      {
        "id": "lookdown",
        "label": "俯视压迫眼神",
        "core": [
          "looking down at viewer",
          "half-closed eyes"
        ],
        "extra": "superior gaze"
      },
      {
        "id": "shadow_eyes",
        "label": "阴影覆眼（黑脸）",
        "core": [
          "shadow over eyes",
          "shaded face"
        ],
        "extra": "glaring, dark eyes"
      },
      {
        "id": "empty",
        "label": "空洞无高光暗眼",
        "core": [
          "empty eyes",
          "wide-eyed"
        ],
        "extra": "no eye highlight"
      },
      {
        "id": "averted",
        "label": "躲闪视线 / 侧目",
        "core": [
          "looking away",
          "averted gaze"
        ],
        "extra": ""
      },
      {
        "id": "half_closed",
        "label": "半睁迷离眼",
        "core": [
          "half-closed eyes"
        ],
        "extra": "bedroom eyes, looking at viewer"
      },
      {
        "id": "sharp",
        "label": "冷峻锐利凝视",
        "core": [
          "sharp gaze",
          "focused eyes"
        ],
        "extra": "looking at viewer"
      },
      {
        "id": "watery",
        "label": "含泪水润眼眸",
        "core": [
          "watery eyes",
          "tears"
        ],
        "extra": "looking up at viewer"
      },
      {
        "id": "wink",
        "label": "单眼 Wink",
        "core": [
          "one eye closed",
          "wink"
        ],
        "extra": "looking at viewer"
      },
      {
        "id": "closed",
        "label": "紧闭双眼",
        "core": [
          "closed eyes"
        ],
        "extra": ""
      }
    ]
  },
  {
    "key": "mouth",
    "label": "③ 嘴型微调",
    "options": [
      {
        "id": "default",
        "label": "默认自然",
        "core": [],
        "extra": ""
      },
      {
        "id": "frown",
        "label": "嫌弃撇嘴",
        "core": [
          "frown",
          "grimace"
        ],
        "extra": "displeased mouth"
      },
      {
        "id": "flat",
        "label": "冷漠抿唇（无笑）",
        "core": [
          "closed mouth",
          "straight mouth"
        ],
        "extra": "serious mouth"
      },
      {
        "id": "pout",
        "label": "傲娇鼓嘴",
        "core": [
          "pout",
          "puffed cheeks"
        ],
        "extra": ""
      },
      {
        "id": "smirk",
        "label": "嘴角冷笑 / 坏笑",
        "core": [
          "smirk",
          "seductive smile"
        ],
        "extra": ""
      },
      {
        "id": "closed_soft",
        "label": "害羞微抿小笑",
        "core": [
          "shy smile",
          "closed mouth"
        ],
        "extra": ""
      },
      {
        "id": "smile",
        "label": "明朗微笑",
        "core": [
          "smile",
          "cheerful smile"
        ],
        "extra": ""
      },
      {
        "id": "bite_lip",
        "label": "轻咬下唇",
        "core": [
          "biting lip"
        ],
        "extra": ""
      },
      {
        "id": "parted",
        "label": "微张喘息唇",
        "core": [
          "parted lips"
        ],
        "extra": "slightly open mouth"
      }
    ]
  },
  {
    "key": "blush",
    "label": "④ 潮红与面部氛围",
    "options": [
      {
        "id": "none",
        "label": "自然净面",
        "core": [],
        "extra": ""
      },
      {
        "id": "light",
        "label": "淡粉微红",
        "core": [],
        "extra": "light blush"
      },
      {
        "id": "blush",
        "label": "害羞脸红",
        "core": [
          "blush"
        ],
        "extra": "cheek blush"
      },
      {
        "id": "full_flush",
        "label": "强烈潮红（满脸发烫）",
        "core": [
          "heavy blush",
          "full-face blush"
        ],
        "extra": "nose blush, flushed cheeks"
      },
      {
        "id": "shaded",
        "label": "黑脸暗影压迫",
        "core": [
          "shaded face",
          "gloom (expression)"
        ],
        "extra": "dramatic face shadow, menacing"
      },
      {
        "id": "sweat_blush",
        "label": "紧张汗珠 + 泛红",
        "core": [
          "blush",
          "sweatdrop"
        ],
        "extra": "nervous sweat"
      }
    ]
  }
];

const STUDIO_EXPR_WEIGHTS = [
  { id: "1.15", label: "柔和 1.15", val: 1.15 },
  { id: "1.25", label: "标准 1.25", val: 1.25 },
  { id: "1.35", label: "强烈 1.35", val: 1.35 },
];

function buildStudioExprEntry(cfg) {
  const c = {
    mood: "disdain", eyes: "narrowed", mouth: "frown", blush: "none", weight: "1.3",
    ...(cfg || {}),
  };
  const wVal = parseFloat(c.weight || "1.25") || 1.25;
  const wMain = String(Math.round(wVal * 100) / 100);
  const wSub = String(Math.round(Math.max(1.1, wVal - 0.08) * 100) / 100);
  const coreSeen = new Set();
  const extraSeen = new Set();
  const coreOut = [];
  const extraOut = [];
  const labelParts = [];

  STUDIO_EXPR_AXES.forEach(ax => {
    const picked = ax.options.find(o => o.id === c[ax.key]) || ax.options[0];
    if (!picked) return;
    c[ax.key] = picked.id;
    if (picked.id !== "none" && picked.id !== "default") {
      labelParts.push(picked.label.replace(/（.*?）/g, ""));
    }
    (picked.core || []).forEach(tok => {
      const k = tok.toLowerCase();
      if (!coreSeen.has(k)) {
        coreSeen.add(k);
        coreOut.push(tok);
      }
    });
    String(picked.extra || "").split(",").map(s => s.trim()).filter(Boolean).forEach(tok => {
      const k = tok.toLowerCase();
      if (!coreSeen.has(k) && !extraSeen.has(k)) {
        extraSeen.add(k);
        extraOut.push(tok);
      }
    });
  });

  const weightedCore = coreOut.map((tok, i) => `(${tok}:${i < 2 ? wMain : wSub})`);
  const tags = [...weightedCore, ...extraOut].join(", ");
  const summary = labelParts.length ? labelParts.slice(0, 3).join(" · ") : "自定义表情";
  return {
    id: "expr_studio_custom",
    catId: "__EXPR__",
    name: `😊 ${summary}`,
    tags,
    exprCfg: c,
  };
}

// Dedicated Male Character Effects & NSFW Anatomy/Interaction Studio (duo_fm)
const STUDIO_MALE_FX_PRESETS = [];

const STUDIO_MALE_FX_SINGLE_AXES = [
  {
    "key": "framing",
    "label": "① 男角出镜与机位控制",
    "options": [
      {
        "id": "default",
        "label": "完整出镜",
        "core": [],
        "extra": ""
      },
      {
        "id": "faceless",
        "label": "无头/遮脸（聚焦女主）",
        "core": [
          "faceless male",
          "head out of frame"
        ],
        "extra": "solo focus"
      },
      {
        "id": "pov",
        "label": "第一人称 POV 视角",
        "core": [
          "pov",
          "pov hands"
        ],
        "extra": "male pov, head out of frame"
      },
      {
        "id": "lower_body",
        "label": "仅腰胯下半身入镜",
        "core": [
          "faceless male",
          "torso out of frame"
        ],
        "extra": "head out of frame, solo focus"
      },
      {
        "id": "silhouette",
        "label": "暗影剪影压迫感",
        "core": [
          "faceless male",
          "dark male figure"
        ],
        "extra": "shadow, dramatic contrast"
      }
    ]
  },
  {
    "key": "build",
    "label": "② 男性体型与肤色质感",
    "options": [
      {
        "id": "default",
        "label": "默认匀称",
        "core": [],
        "extra": ""
      },
      {
        "id": "slender",
        "label": "修长清瘦美型",
        "core": [
          "slender male"
        ],
        "extra": "tall male, narrow waist"
      },
      {
        "id": "toned",
        "label": "宽肩薄肌精壮",
        "core": [
          "toned male",
          "broad shoulders"
        ],
        "extra": "abs, athletic build, sweat"
      },
      {
        "id": "muscular",
        "label": "健壮肌肉青筋",
        "core": [
          "muscular male",
          "pecs"
        ],
        "extra": "abs, veins on arms, strong build, sweat"
      },
      {
        "id": "tanned_muscle",
        "label": "小麦古铜肌肉 + 汗光",
        "core": [
          "dark-skinned male",
          "muscular male"
        ],
        "extra": "glistening sweat, veins, contrasting skin tone"
      },
      {
        "id": "mature_heavy",
        "label": "高大壮硕体型差",
        "core": [
          "size difference",
          "large male"
        ],
        "extra": "broad chest, mature male, height difference"
      }
    ]
  }
];

const STUDIO_MALE_FX_MULTI_AXES = [
  {
    "key": "actions",
    "label": "⑥ 男角手部与支配互动（可多选叠加）",
    "options": [
      {
        "id": "hold_waist",
        "label": "揽腰贴紧",
        "core": [
          "arms around waist"
        ],
        "extra": "holding waist"
      },
      {
        "id": "chin_hold",
        "label": "轻挑下巴",
        "core": [
          "chin grab"
        ],
        "extra": "holding chin"
      },
      {
        "id": "hand_interlock",
        "label": "十指紧扣",
        "core": [
          "interlocked fingers"
        ],
        "extra": "holding hands"
      },
      {
        "id": "headpat",
        "label": "轻抚发丝",
        "core": [
          "hand on head"
        ],
        "extra": "stroking hair"
      }
    ]
  }
];

const STUDIO_MALE_FX_WEIGHTS = [
  { id: "1.15", label: "克制 1.15", val: 1.15 },
  { id: "1.3", label: "标准 1.30", val: 1.3 },
  { id: "1.4", label: "强烈 1.40", val: 1.4 },
];

function buildStudioMaleFxEntry(cfg) {
  const c = {
    framing: "default",
    build: "default",
    anatomy: "none",
    ejaculation: "none",
    cum_zones: [],
    actions: [],
    weight: "1.3",
    ...(cfg || {}),
  };
  c.cum_zones = Array.isArray(c.cum_zones) ? [...c.cum_zones] : [];
  c.actions = Array.isArray(c.actions) ? [...c.actions] : [];
  const wVal = parseFloat(c.weight || "1.3") || 1.3;
  const wMain = String(Math.round(wVal * 100) / 100);
  const wSub = String(Math.round(Math.max(1.12, wVal - 0.1) * 100) / 100);

  const coreSeen = new Set();
  const extraSeen = new Set();
  const coreOut = [];
  const extraOut = [];
  const labelParts = [];
  let hasNsfw = false;

  const consumeOpt = (opt) => {
    if (!opt) return;
    if (opt.nsfw) hasNsfw = true;
    if (opt.id !== "none" && opt.id !== "default") {
      labelParts.push(opt.label.replace(/（.*?）/g, ""));
    }
    (opt.core || []).forEach(tok => {
      const k = tok.toLowerCase();
      if (!coreSeen.has(k)) {
        coreSeen.add(k);
        coreOut.push(tok);
      }
    });
    String(opt.extra || "").split(",").map(s => s.trim()).filter(Boolean).forEach(tok => {
      const k = tok.toLowerCase();
      if (!coreSeen.has(k) && !extraSeen.has(k)) {
        extraSeen.add(k);
        extraOut.push(tok);
      }
    });
  };

  STUDIO_MALE_FX_SINGLE_AXES.forEach(ax => {
    const picked = ax.options.find(o => o.id === c[ax.key]) || ax.options[0];
    if (picked) {
      c[ax.key] = picked.id;
      consumeOpt(picked);
    }
  });
  STUDIO_MALE_FX_MULTI_AXES.forEach(ax => {
    const pickedIds = c[ax.key] || [];
    ax.options.forEach(opt => {
      if (pickedIds.includes(opt.id)) consumeOpt(opt);
    });
  });

  if (coreOut.length === 0 && extraOut.length === 0) {
    return null;
  }
  const weightedCore = coreOut.map((tok, i) => `(${tok}:${i < 4 ? wMain : wSub})`);
  const tags = [...weightedCore, ...extraOut].join(", ");
  const summary = labelParts.slice(0, 3).join(" · ") || "男角效果";
  return {
    id: "male_fx_studio",
    catId: "__MALE_FX__",
    name: `${hasNsfw ? "🔥" : "🧑"} ${summary}`,
    tags,
    maleFxCfg: c,
  };
}

// Dedicated Insertion / Contact & Cross-Section Fine-Tuning Studio (NSFW-gated, stackable with any posture/skeleton)
// Dynamic interaction/overlay studio slots (populated at runtime by enabled extension packs)
const STUDIO_INSERTION_PRESETS = [];
const STUDIO_INSERTION_SINGLE_AXES = [];
const STUDIO_INSERTION_MULTI_AXES = [];
const STUDIO_INSERTION_WEIGHTS = [
  { id: "1.15", label: "克制 1.15", val: 1.15 },
  { id: "1.3", label: "标准 1.30", val: 1.3 },
  { id: "1.4", label: "强烈 1.40", val: 1.4 },
];

function buildStudioInsertionEntry(cfg) {
  const c = {
    stage: "none",
    xray: "none",
    angle: "default",
    extras: [],
    weight: "1.35",
    ...(cfg || {}),
  };
  c.extras = Array.isArray(c.extras) ? [...c.extras] : [];
  const wVal = parseFloat(c.weight || "1.35") || 1.35;
  const wMain = String(Math.round(wVal * 100) / 100);
  const wSub = String(Math.round(Math.max(1.15, wVal - 0.1) * 100) / 100);

  const coreSeen = new Set();
  const extraSeen = new Set();
  const coreOut = [];
  const extraOut = [];
  const labelParts = [];

  const consumeOpt = (opt) => {
    if (!opt) return;
    if (opt.id !== "none" && opt.id !== "default") {
      labelParts.push(opt.label.replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+/, "").replace(/（.*?）/g, "").trim());
    }
    (opt.core || []).forEach(tok => {
      const k = tok.toLowerCase();
      if (!coreSeen.has(k)) {
        coreSeen.add(k);
        coreOut.push(tok);
      }
    });
    String(opt.extra || "").split(",").map(s => s.trim()).filter(Boolean).forEach(tok => {
      const k = tok.toLowerCase();
      if (!coreSeen.has(k) && !extraSeen.has(k)) {
        extraSeen.add(k);
        extraOut.push(tok);
      }
    });
  };

  STUDIO_INSERTION_SINGLE_AXES.forEach(ax => {
    const picked = ax.options.find(o => o.id === c[ax.key]) || ax.options[0];
    if (picked) {
      c[ax.key] = picked.id;
      consumeOpt(picked);
    }
  });
  STUDIO_INSERTION_MULTI_AXES.forEach(ax => {
    const pickedIds = c[ax.key] || [];
    ax.options.forEach(opt => {
      if (pickedIds.includes(opt.id)) consumeOpt(opt);
    });
  });

  if (coreOut.length === 0 && extraOut.length === 0) {
    return null;
  }
  const weightedCore = coreOut.map((tok, i) => `(${tok}:${i < 5 ? wMain : wSub})`);
  const tags = [...weightedCore, ...extraOut].join(", ");
  const summary = labelParts.slice(0, 3).join(" · ") || "结合方式";
  return {
    id: "state_insertion",
    catId: "__INSERTION__",
    name: `🔥 ${summary}`,
    tags,
    nsfw: true,
    insertionCfg: c,
  };
}

function isStudioModifierEntry(entry, extraMultiIds) {
  if (!entry) return false;
  const cid = entry.catId || "";
  if (STUDIO_MODIFIER_CAT_IDS.has(cid)) return true;
  if (extraMultiIds && extraMultiIds.has(cid)) return true;
  return false;
}

// 4-Axis Environment Fine-Tuning Studio (overlays seamlessly onto any preset scene or standalone)
const STUDIO_SCENE_ENV_AXES = [
  {
    key: "time_weather",
    label: "① 时段与天气",
    options: [
      { id: "default", label: "保持场景默认", tags: "" },
      { id: "morning", label: "清晨柔光", tags: "morning light, soft sunrise, fresh air" },
      { id: "sunset", label: "黄金黄昏", tags: "golden hour, sunset, warm orange sunlight, long shadows" },
      { id: "blue_hour", label: "蓝调暮色", tags: "twilight, blue hour, deep indigo sky, dusk" },
      { id: "moonlight", label: "深夜满月", tags: "night, moonlight, silver moonbeams, starry sky" },
      { id: "rain", label: "窗外雨夜", tags: "rain, rainy night, wet glass, raindrops on window" },
      { id: "snow", label: "漫天飘雪", tags: "snowing, falling snow, winter night" },
      { id: "mist", label: "氤氲雾气 / 蒸汽", tags: "mist, steam, hazy atmosphere, volumetric fog" },
    ],
  },
  {
    key: "lighting",
    label: "② 打光方向与色调",
    options: [
      { id: "default", label: "保持场景默认", tags: "" },
      { id: "tyndall", label: "丁达尔逆光", tags: "volumetric lighting, god rays, backlighting, rim light" },
      { id: "window_side", label: "窗边侧光", tags: "window light, dramatic side lighting, chiaroscuro" },
      { id: "neon_cyber", label: "粉紫/冰蓝霓虹", tags: "neon lighting, magenta and cyan rim light, glowing reflections" },
      { id: "warm_candle", label: "暖黄烛光/台灯", tags: "candlelight, warm amber glow, flickering shadows" },
      { id: "cold_moon", label: "冷蓝月光轮廓", tags: "cool blue moonlight, silver rim light, dark moody shadows" },
      { id: "crimson_mood", label: "暗红魅惑氛围", tags: "crimson red lighting, dim sensual lighting, dramatic shadows" },
      { id: "studio_soft", label: "高级棚拍柔光", tags: "soft diffused studio lighting, clean rim light" },
    ],
  },
  {
    key: "dof",
    label: "③ 景深与空间层次",
    options: [
      { id: "default", label: "默认景深", tags: "" },
      { id: "heavy_bokeh", label: "强虚化聚焦人物", tags: "(depth of field:1.3), (bokeh:1.25), blurred background" },
      { id: "wide_env", label: "完整宏大场景", tags: "wide shot, detailed background, rich architecture" },
      { id: "vignette", label: "电影暗角聚光", tags: "cinematic vignette, spotlight on subject, dark edges" },
    ],
  },
  {
    key: "particles",
    label: "④ 漂浮粒子与空气感",
    options: [
      { id: "default", label: "无额外粒子", tags: "" },
      { id: "dust", label: "浮尘光斑", tags: "dust motes, floating light particles" },
      { id: "stardust", label: "星屑微光", tags: "glowing stardust, floating stars, ethereal sparkles" },
      { id: "petals", label: "飘落花瓣", tags: "falling petals, flower petals" },
      { id: "smoke", label: "微醺烟雾光束", tags: "hazy smoke, volumetric light beams, atmospheric haze" },
    ],
  },
];

function buildStudioSceneEnvTags(envCfg) {
  if (!envCfg || typeof envCfg !== "object") return "";
  const out = [];
  const seen = new Set();
  STUDIO_SCENE_ENV_AXES.forEach(ax => {
    const picked = ax.options.find(o => o.id === envCfg[ax.key]);
    if (!picked || !picked.tags) return;
    picked.tags.split(",").map(s => s.trim()).filter(Boolean).forEach(tok => {
      const k = tok.toLowerCase();
      if (!seen.has(k)) { seen.add(k); out.push(tok); }
    });
  });
  return out.join(", ");
}

function buildStudioSceneEnvLabel(envCfg) {
  if (!envCfg || typeof envCfg !== "object") return "";
  const parts = [];
  STUDIO_SCENE_ENV_AXES.forEach(ax => {
    const picked = ax.options.find(o => o.id === envCfg[ax.key]);
    if (picked && picked.id !== "default") parts.push(picked.label);
  });
  return parts.join(" · ");
}

// Curated Built-in Full Loadout Presets (one-click restore of Char + Outfit + Mods + Pose + Scene + Env + Style)
const STUDIO_BUILTIN_FULL_PRESETS = [
  {
    "id": "builtin_sfw_gothic_cathedral",
    "name": "🏛️ 哥特教堂 · 礼服回眸（通用示范）",
    "desc": "SFW 示范方案：哥特暗黑礼服 + 纯透黑丝 + 长款歌剧手套 + 哥特教堂彩窗光影",
    "nsfw": false,
    "personMode": "solo",
    "charMode": "my_oc",
    "selectedWardrobe": {
      "theme_gothic_lolita": {
        "catId": "03_uniform_theme",
        "name": "哥特暗黑洛丽塔洋装",
        "tags": ""
      },
      "acc_sheer_black_pantyhose_pure": {
        "catId": "12_legwear_acc",
        "name": "纯透微光黑丝连裤袜",
        "tags": ""
      },
      "acc_gloves_opera": {
        "catId": "12b_gloves_jewelry",
        "name": "长款丝绒歌剧手套",
        "tags": ""
      }
    },
    "selectedPoses": {
      "stand_lookback": {
        "catId": "01_stand",
        "name": "回眸站姿",
        "tags": ""
      }
    },
    "selectedScene": {
      "id": "scene_gothic_cathedral",
      "catId": "03_castle_gothic",
      "name": "哥特大教堂彩绘玻璃"
    },
    "sceneEnv": {
      "time_weather": "moonlit",
      "lighting": "rim_glow",
      "dof": "cinematic_bokeh",
      "particles": "dust_motes"
    },
    "selectedStyleId": "twitter_cel_crisp",
    "selectedStyleName": "推特清透厚涂 / 平涂精线",
    "renderSize": "832x1216",
    "renderQuality": "draft",
    "usePoseCn": true
  },
  {
    "id": "builtin_sfw_classroom_sunset",
    "name": "🏫 夕阳教室 · 清透学院制服（通用示范）",
    "desc": "SFW 示范方案：日系学院制服 + 窗边夕阳金光 + 清透平涂画风",
    "nsfw": false,
    "personMode": "solo",
    "charMode": "my_oc",
    "selectedWardrobe": {
      "theme_jk_sailor": {
        "catId": "03_uniform_theme",
        "name": "经典日系学院制服",
        "tags": ""
      },
      "acc_white_pantyhose": {
        "catId": "12_legwear_acc",
        "name": "纯白丝袜",
        "tags": ""
      }
    },
    "selectedPoses": {
      "sit_window": {
        "catId": "02_sit",
        "name": "窗边坐姿",
        "tags": ""
      }
    },
    "selectedScene": {
      "id": "scene_classroom_sunset",
      "catId": "02_classroom_campus",
      "name": "夕阳教室窗边"
    },
    "sceneEnv": {
      "time_weather": "golden_hour",
      "lighting": "sunbeams",
      "dof": "soft_bokeh",
      "particles": "none"
    },
    "selectedStyleId": "twitter_cel_crisp",
    "selectedStyleName": "推特清透厚涂 / 平涂精线",
    "renderSize": "832x1216",
    "renderQuality": "draft",
    "usePoseCn": false
  }
];

function buildStudioDecoItem(typeId, partId, finishId, revealId) {
  const t = STUDIO_DECO_TYPES.find(x => x.id === typeId) || STUDIO_DECO_TYPES[0];
  const p = STUDIO_DECO_PARTS.find(x => x.id === partId) || STUDIO_DECO_PARTS[0];
  const f = STUDIO_DECO_FINISHES.find(x => x.id === finishId) || STUDIO_DECO_FINISHES[0];
  const r = STUDIO_DECO_REVEALS.find(x => x.id === revealId) || STUDIO_DECO_REVEALS[0];
  const hasReveal = t.kind === "tattoo" && r.id !== "direct";
  const id = `deco_${t.id}_${p.id}_${f.id}${hasReveal ? "_" + r.id : ""}`;
  const cleanPart = p.name.replace(/（.*?）/g, "");
  const suffixParts = [];
  if (f.id !== "default") suffixParts.push(f.name);
  if (hasReveal && r.short) suffixParts.push(r.short);
  const name = `✨${cleanPart}·${t.name}${suffixParts.length ? "(" + suffixParts.join("·") + ")" : ""}`;
  const weighted = [];
  if (t.kind === "tattoo") {
    const wLoc = hasReveal ? 1.35 : 1.2;
    const wType = hasReveal ? 1.38 : 1.15;
    p.tattooTag.split(",").map(s => s.trim()).filter(Boolean).forEach(s => weighted.push([s, wLoc]));
    t.tag.split(",").map(s => s.trim()).filter(Boolean).forEach(s => weighted.push([s, wType]));
    if (f.tag) f.tag.split(",").map(s => s.trim()).filter(Boolean).forEach(s => weighted.push([s, 0]));
    if (hasReveal) {
      let rTag = r.tag;
      if (rTag === "__PART_CUTOUT__") {
        const partCutoutMap = {
          pubic: "(midriff cutout:1.3), (clothes lift:1.25)",
          chest: "(chest cutout:1.3), cleavage cutout",
          shoulder: "(off shoulder:1.25), bare shoulders",
          back: "(backless cutout:1.3), bare back",
          leg: "(high side slit:1.3), (torn pantyhose:1.25)",
        };
        rTag = partCutoutMap[p.id] || "(cutout:1.25), (clothes lift:1.25)";
      }
      rTag.split(",").map(s => s.trim()).filter(Boolean).forEach(s => weighted.push([s, 0]));
    }
  } else {
    weighted.push([`${f.tag ? f.tag + " " : ""}${t.tag} ${p.accTag}`, 1.15]);
  }
  const seen = new Set();
  const out = [];
  weighted.forEach(([tok, w]) => {
    const bareKey = tok.replace(/^\(\s*|\s*(?::[\d.]+)?\s*\)$/g, "").trim().toLowerCase();
    if (!seen.has(bareKey)) {
      seen.add(bareKey);
      out.push(w && !tok.startsWith("(") ? `(${tok}:${w})` : tok);
    }
  });
  return { id, name, tags: out.join(", "), decoCfg: { typeId: t.id, partId: p.id, finishId: f.id, revealId: r.id } };
}

const CHAR_LABELS = {};
const CHAR_HEADERS = {};
const CHAR_GENDERS = {};
function inferCharGender(c) {
  const g = String((c && c.gender) || "").trim().toLowerCase();
  if (g === "male" || g === "female" || g === "duo" || g === "neutral") return g;
  if (c && (c.is_char_mode === false || c.id === "scenery" || c.id === "general")) return "neutral";
  const blob = `${(c && c.header) || ""} ${(c && c.tags) || ""}`;
  if (/\b(2girls|3girls|4girls|multiple girls|2boys|multiple boys)\b/i.test(blob)) return "duo";
  if (/\b(1boy|2boys|faceless male|muscular male|dark-skinned male|tall male|slender male|mature male|fat man|older man|bishounen)\b/i.test(blob) && !/\b1girl\b/i.test(blob)) return "male";
  return "female";
}
function _rebuildCharMaps() {
  Object.keys(CHAR_LABELS).forEach(k => delete CHAR_LABELS[k]);
  Object.keys(CHAR_HEADERS).forEach(k => delete CHAR_HEADERS[k]);
  Object.keys(CHAR_GENDERS).forEach(k => delete CHAR_GENDERS[k]);
  CHARACTERS_LIST.forEach(c => {
    CHAR_LABELS[c.id] = c.label || c.id;
    CHAR_HEADERS[c.id] = c.header || "";
    CHAR_GENDERS[c.id] = inferCharGender(c);
  });
  (PRESET_CHARACTERS_LIST || []).forEach(c => {
    CHAR_LABELS[c.id] = "🎭 " + (c.label || c.id);
    CHAR_HEADERS[c.id] = c.header || "";
    CHAR_GENDERS[c.id] = inferCharGender(c);
  });
}
_rebuildCharMaps();

const DEFAULT_NEG_PROMPT = "lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, blurry, artist name, monochrome yellow tint, sepia, muddy colors, extra hair ornaments, crown, tiara, butterfly hair ornament, veil";

const STUDIO_PERSON_MODES = [
  { id: "solo", label: "单人", tag: "1girl, solo", isMulti: false },
  { id: "duo", label: "双人", tag: "2girls", isMulti: true },
  { id: "multi", label: "多人", tag: "3girls, multiple girls", isMulti: true },
];
const STUDIO_DUO_GENDERS = [
  { id: "auto", label: "自动", tag: "" },
  { id: "ff", label: "双女", tag: "2girls" },
  { id: "fm", label: "男女", tag: "1girl, 1boy" },
  { id: "mm", label: "双男", tag: "2boys" },
];
const _LEGACY_DUO_MAP = { duo_ff: "ff", duo_fm: "fm", duo_mm: "mm" };

function normalizePersonModeState(obj) {
  if (!obj || typeof obj !== "object") return obj;
  const out = { ...obj };
  const rawPm = String(out.personMode || "solo").trim().toLowerCase();
  if (_LEGACY_DUO_MAP[rawPm]) {
    out.personMode = "duo";
    out.duoGender = _LEGACY_DUO_MAP[rawPm];
  } else if (rawPm === "solo" || rawPm === "duo" || rawPm === "multi") {
    out.personMode = rawPm;
  } else {
    out.personMode = "solo";
  }
  const rawDg = String(out.duoGender || "auto").trim().toLowerCase();
  out.duoGender = ["auto", "ff", "fm", "mm"].includes(rawDg) ? rawDg : "auto";
  if (Array.isArray(out.customFullPresets)) {
    out.customFullPresets = out.customFullPresets.map(p => {
      if (!p || typeof p !== "object") return p;
      const ppm = String(p.personMode || "solo").trim().toLowerCase();
      if (_LEGACY_DUO_MAP[ppm]) {
        return { ...p, personMode: "duo", duoGender: p.duoGender || _LEGACY_DUO_MAP[ppm] };
      }
      return p;
    });
  }
  return out;
}

function resolveEffectivePersonMode(personMode, duoGender, primId, secId) {
  const pm = String(personMode || "solo").trim().toLowerCase();
  if (pm === "solo" || pm === "multi" || pm === "duo_ff" || pm === "duo_fm" || pm === "duo_mm") {
    return pm;
  }
  if (pm === "duo") {
    const dg = String(duoGender || "auto").trim().toLowerCase();
    if (dg === "ff" || dg === "duo_ff") return "duo_ff";
    if (dg === "fm" || dg === "duo_fm") return "duo_fm";
    if (dg === "mm" || dg === "duo_mm") return "duo_mm";
    const pg = CHAR_GENDERS[primId] || "";
    const sg = CHAR_GENDERS[secId] || "";
    if (pg === "male" && sg === "male") return "duo_mm";
    if ((pg === "male" && sg === "female") || (pg === "female" && sg === "male")) return "duo_fm";
    if (pg === "male" || sg === "male") return "duo_fm";
    return "duo_ff";
  }
  return "solo";
}

function getDuoPairLabel(effPm) {
  if (effPm === "duo_mm") return "双男";
  if (effPm === "duo_fm") return "男女";
  return "双女";
}

function getPersonModeDisplayLabel(personMode, duoGender, primId, secId) {
  const eff = resolveEffectivePersonMode(personMode, duoGender, primId, secId);
  if (eff === "solo") return "单人";
  if (eff === "multi") return "多人";
  return `双人 · ${getDuoPairLabel(eff)}`;
}

function resolvePersonCountTags(pm, primId, secId, duoGender) {
  const eff = resolveEffectivePersonMode(pm || "solo", duoGender || "auto", primId, secId);
  const pg = CHAR_GENDERS[primId] || "";
  const sg = CHAR_GENDERS[secId] || "";
  if (eff === "solo") return pg === "male" ? "1boy, solo" : "1girl, solo";
  if (eff === "duo_ff") return "2girls";
  if (eff === "duo_fm") return "1girl, 1boy";
  if (eff === "duo_mm") return "2boys";
  if (eff === "multi") {
    if (pg === "male" && sg === "male") return "multiple boys, multiple people";
    if (pg === "male" || sg === "male") return "multiple people, 1boy";
    return "3girls, multiple girls";
  }
  return "";
}
const _STUDIO_QUALITY_LOW = new Set(["masterpiece", "best quality", "newest", "absurdres", "highres"]);
const _STUDIO_COUNT_LOW = new Set(["1girl", "solo", "2girls", "3girls", "4girls", "1boy", "2boys", "multiple girls", "multiple boys", "multiple people"]);

// Curated Starter Mini-Presets for the Scratch-style Block Composer (自由小组合：姿势+手势 / 配饰+表情 / 场景+光影等)
const STUDIO_BUILTIN_BLOCK_SNIPPETS = [
  {
    "id": "snip_succubus_queen",
    "name": "魅魔角翼尾 + 女王俯视蔑笑",
    "group": "配饰+表情",
    "nsfw": false,
    "blocks": [
      {
        "kind": "acc",
        "label": "😈 魔族 / 魅魔（角+小翼+爱心尾）",
        "tags": "(demon horns:1.3), curved horns, (small demon wings:1.25), low wings, bat wings, (demon tail:1.3), (heart-shaped tail tip:1.25), spade tail, pointy ears",
        "weight": 1
      },
      {
        "kind": "expr",
        "label": "👑 女王俯视蔑笑",
        "tags": "(smug:1.3), (condescending:1.3), (looking down at viewer:1.22), (half-closed eyes:1.22), (smirk:1.22), seductive confidence, superior gaze",
        "weight": 1
      }
    ]
  },
  {
    "id": "snip_club_neon_mood",
    "name": "夜店 VIP 卡座 + 粉紫霓虹 + 烟雾虚化",
    "group": "场景+光影",
    "nsfw": false,
    "blocks": [
      {
        "kind": "scene",
        "label": "🍸 暗调夜店 VIP 卡座",
        "tags": "indoors, nightclub, VIP leather booth, neon pink and cyan lighting, laser beams, dance floor bokeh, hazy club atmosphere, rim light",
        "weight": 1
      },
      {
        "kind": "scene",
        "label": "🌫️ 霓虹烟雾 + 强虚化聚焦",
        "tags": "neon lighting, magenta and cyan rim light, (depth of field:1.3), (bokeh:1.25), hazy smoke, volumetric light beams",
        "weight": 1
      }
    ]
  }
];

function _mergeArrById(targetArr, extArr, prepend) {
  if (!Array.isArray(targetArr) || !Array.isArray(extArr) || !extArr.length) return;
  const seen = new Set(targetArr.map(x => x && x.id).filter(Boolean));
  const fresh = extArr.filter(x => x && (!x.id || !seen.has(x.id)));
  if (!fresh.length) return;
  if (prepend) targetArr.unshift(...fresh);
  else targetArr.push(...fresh);
}

function _sanitizeStateWhenNsfwDisabled() {
  if (STUDIO_PACK_CAPS.enablesNsfwFilter) return;
  try {
    const st = StudioStore.get();
    const patch = {};
    if (st.contentFilter && st.contentFilter !== "sfw") {
      patch.contentFilter = "sfw";
    }
    const NSFW_ONLY_W_CATS = new Set(["06_private_undress", "12c_toys_bondage"]);
    const NSFW_ONLY_W_IDS = new Set(["state_insertion", "state_male_fx"]);
    const cleanW = (obj) => {
      if (!obj || typeof obj !== "object") return { obj, changed: false };
      let changed = false;
      const out = {};
      Object.entries(obj).forEach(([k, v]) => {
        if (!v || NSFW_ONLY_W_IDS.has(k) || NSFW_ONLY_W_CATS.has(v.catId) || v.nsfw) {
          changed = true;
        } else {
          out[k] = v;
        }
      });
      return { obj: out, changed };
    };
    const w1 = cleanW(st.selectedWardrobe);
    if (w1.changed) patch.selectedWardrobe = w1.obj;
    const w2 = cleanW(st.secondWardrobe);
    if (w2.changed) patch.secondWardrobe = w2.obj;
    if (st.selectedPoses && typeof st.selectedPoses === "object") {
      const NSFW_P_CATS = new Set(["06_private_poses", "08_dom_sub_mating_skeletons"]);
      let pChanged = false;
      const pOut = {};
      Object.entries(st.selectedPoses).forEach(([k, v]) => {
        if (!v || NSFW_P_CATS.has(v.catId) || v.nsfw) pChanged = true;
        else pOut[k] = v;
      });
      if (pChanged) patch.selectedPoses = pOut;
    }
    if (Object.keys(patch).length) {
      StudioStore.set(patch);
    }
  } catch {}
}

function applyStudioPackBundle(bundle) {
  if (!bundle || typeof bundle !== "object") return;
  STUDIO_PACK_CAPS.loaded = true;
  STUDIO_PACK_CAPS.packs = Array.isArray(bundle.packs) ? bundle.packs : [];
  STUDIO_PACK_CAPS.allPacks = Array.isArray(bundle.all_packs) ? bundle.all_packs : [];
  STUDIO_PACK_CAPS.dlcPages = Array.isArray(bundle.dlc_pages) ? bundle.dlc_pages : [];
  STUDIO_PACK_CAPS.enablesNsfwFilter = !!bundle.enables_nsfw_filter;
  STUDIO_PACK_CAPS.hasInsertionStudio = !!bundle.has_insertion_studio;
  STUDIO_PACK_CAPS.hasMaleFxNsfw = !!bundle.has_male_fx_nsfw;
  STUDIO_PACK_CAPS.guards = (bundle.guards && typeof bundle.guards === "object") ? bundle.guards : {};
  if (typeof _agySearchCache !== "undefined") _agySearchCache = null;
  if (!STUDIO_PACK_CAPS.enablesNsfwFilter) {
    _sanitizeStateWhenNsfwDisabled();
  }
  if (typeof _syncSidebarCfUI === "function") {
    try { _syncSidebarCfUI(); } catch (e) {}
  }
  if (typeof updateSidebarLoadout === "function") {
    try { updateSidebarLoadout(); } catch (e) {}
  }
  if (typeof _renderDlcNavSlots === "function") {
    try { _renderDlcNavSlots(); } catch (e) {}
  }

  const st = bundle.studios || {};
  _mergeArrById(STUDIO_DECO_TYPES, st.deco_types, true);
  _mergeArrById(STUDIO_DECO_PARTS, st.deco_parts, true);
  _mergeArrById(STUDIO_DECO_REVEALS, st.deco_reveals, false);
  _mergeArrById(STUDIO_CUTOUT_PRESETS, st.cutout_presets, false);
  _mergeArrById(STUDIO_SPECIES_PRESETS, st.species_presets, false);
  _mergeArrById(STUDIO_MODIFIER_COMBOS, st.modifier_combos, false);
  _mergeArrById(STUDIO_EXPR_PRESETS, st.expr_presets, false);
  _mergeArrById(STUDIO_BUILTIN_FULL_PRESETS, st.full_presets, true);
  _mergeArrById(STUDIO_BUILTIN_BLOCK_SNIPPETS, st.block_snippets, true);

  if (st.mod_subs && typeof st.mod_subs === "object") {
    Object.assign(STUDIO_MOD_SUBS, st.mod_subs);
  }
  if (st.expr_axes_ext && typeof st.expr_axes_ext === "object") {
    Object.entries(st.expr_axes_ext).forEach(([axKey, opts]) => {
      const ax = STUDIO_EXPR_AXES.find(a => a.key === axKey);
      if (ax && Array.isArray(opts)) _mergeArrById(ax.options, opts, false);
    });
  }
  if (st.male_fx && typeof st.male_fx === "object") {
    _mergeArrById(STUDIO_MALE_FX_PRESETS, st.male_fx.presets, false);
    const applyAxisExt = (targetAxes, extMap) => {
      if (!extMap || typeof extMap !== "object") return;
      Object.entries(extMap).forEach(([axKey, spec]) => {
        if (!spec || typeof spec !== "object") return;
        let ax = targetAxes.find(a => a.key === axKey);
        if (!ax && spec.full_axis) {
          targetAxes.push(JSON.parse(JSON.stringify(spec.full_axis)));
        } else if (ax && Array.isArray(spec.options)) {
          _mergeArrById(ax.options, spec.options, false);
        }
      });
    };
    applyAxisExt(STUDIO_MALE_FX_SINGLE_AXES, st.male_fx.single_axes_ext);
    applyAxisExt(STUDIO_MALE_FX_MULTI_AXES, st.male_fx.multi_axes_ext);
  }
  if (st.insertion && typeof st.insertion === "object") {
    _mergeArrById(STUDIO_INSERTION_PRESETS, st.insertion.presets, false);
    if (Array.isArray(st.insertion.single_axes) && st.insertion.single_axes.length && !STUDIO_INSERTION_SINGLE_AXES.length) {
      STUDIO_INSERTION_SINGLE_AXES.push(...st.insertion.single_axes);
    }
    if (Array.isArray(st.insertion.multi_axes) && st.insertion.multi_axes.length && !STUDIO_INSERTION_MULTI_AXES.length) {
      STUDIO_INSERTION_MULTI_AXES.push(...st.insertion.multi_axes);
    }
    if (Array.isArray(st.insertion.weights) && st.insertion.weights.length) {
      STUDIO_INSERTION_WEIGHTS.splice(0, STUDIO_INSERTION_WEIGHTS.length, ...st.insertion.weights);
    }
  }
}

function defaultState() {
  return {
    charMode: DEFAULT_CHAR_MODE,
    contentFilter: "all",     // "sfw" (安全) | "all" (全显示) | "nsfw" (仅NSFW)
    personMode: "solo",       // "solo" | "duo" | "multi" (auto-migrates legacy duo_ff / duo_fm / duo_mm)
    duoGender: "auto",        // "auto" | "ff" | "fm" | "mm" (used when personMode === "duo")
    secondCharMode: "",       // optional 2nd character id when personMode !== "solo"
    secondWardrobe: {},       // { id: { catId, name, tags } } independent outfit/mods for 2nd character
    secondCharNote: "",       // optional extra appearance/expression/action tags for 2nd character
    secondCharSide: "",       // "" | "right" (主左/副右) | "left" (副左/主右) | "front" (主前/副后) | "back" (副前/主后)
    regionalAxis: "lr", regionalPct: 50,
    dualRegionalSplit: true,  // ComfyUI soft-feathered L/R regional conditioning for duo_ff / duo_fm / duo_mm
    selectedWardrobe: {},   // { id: { catId, name, tags } }
    customModifierCombos: [], // [{ id, name, desc, items: [{ id, catId, name, tags }] }]
    customFullPresets: [],    // [{ id, name, charMode, selectedWardrobe, selectedPoses, selectedStyleId, selectedStyleName, selectedStyleTags, renderSize, renderQuality, usePoseCn, summary }]
    composerBlocks: [],       // Scratch-style visual prompt blocks persisted across sessions
    composerAutoSync: true,   // Default ON: auto-sync Composer blocks with Workbench loadout & prompt
    composerSyncedSig: "",    // Fingerprint of last Workbench loadout synced into Composer
    customBlockSnippets: [],  // User-made mini-presets (e.g. 手势+姿势 / 配饰+表情)
    selectedPoses: {},      // { id: { catId, name, tags, skeleton_file } }
    selectedScene: null,    // { id, catId, name, tags, preview }
    sceneEnv: null,         // { time_weather, lighting, dof, particles }
    selectedStyleId: "twitter_cel_crisp",
    selectedStyleName: "推特清透厚涂 / 平涂精线",
    selectedStyleTags: "",
    currentPrompt: "",
    negPrompt: "",
    renderSeed: "",
    renderSize: "832x1216",
    renderQuality: "draft",
    checkpointName: "",
    usePoseCn: false,
    poseCnStrength: 0.65,
    poseCnEnd: 0.70,
    modelName: "gemma3:12b",
    cpuOnly: false,
    baseTags: "",
    zhInst: "",
    feedbackInput: "",
    lastRenderInfo: null,
    versionStack: [],
    has_ref_image: false,
  };
}

let _memState = null;
function _readLocal() {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (raw) {
      const merged = normalizePersonModeState({ ...defaultState(), ...JSON.parse(raw) });
      return merged;
    }
  } catch (e) {}
  return defaultState();
}

const StudioStore = {
  get() {
    if (!_memState) _memState = _readLocal();
    return _memState;
  },
  reloadFromLocal() {
    _memState = _readLocal();
    updateSidebarLoadout();
    return _memState;
  },
  set(patch) {
    const cleanPatch = { ...(patch || {}) };
    if (cleanPatch.personMode && _LEGACY_DUO_MAP[String(cleanPatch.personMode).toLowerCase()]) {
      cleanPatch.duoGender = cleanPatch.duoGender || _LEGACY_DUO_MAP[String(cleanPatch.personMode).toLowerCase()];
      cleanPatch.personMode = "duo";
    }
    const next = normalizePersonModeState({ ...this.get(), ...cleanPatch });
    _memState = next;
    try { localStorage.setItem(STORE_KEY, JSON.stringify(next)); } catch (e) {}
    try {
      fetch("/api/state", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cleanPatch),
        keepalive: true,
      }).catch(() => {});
    } catch (e) {}
    updateSidebarLoadout();
    return next;
  },
  async syncFromServer() {
    try {
      const cfgRes = await fetch("/api/config", { cache: "no-store" });
      if (cfgRes.ok) {
        const cfg = await cfgRes.json();
        if (cfg.studio_title) {
          STUDIO_TITLE = cfg.studio_title;
          const bt = document.querySelector(".brand-title");
          if (bt) bt.textContent = STUDIO_TITLE;
        }
        this.macProfile = cfg.mac_profile || "";
        if (cfg.comfy_url) STUDIO_COMFY_URL = String(cfg.comfy_url).replace(/\/+$/, "");
        if (cfg.default_char_mode) DEFAULT_CHAR_MODE = cfg.default_char_mode;
        if (Array.isArray(cfg.preset_characters)) {
          PRESET_CHARACTERS_LIST = cfg.preset_characters;
        }
        if (Array.isArray(cfg.characters) && cfg.characters.length) {
          CHARACTERS_LIST = cfg.characters;
        }
        _rebuildCharMaps();
      }
    } catch (e) {}
    try {
      const pkRes = await fetch("/api/packs/bundle", { cache: "no-store" });
      if (pkRes.ok) {
        const pkBundle = await pkRes.json();
        applyStudioPackBundle(pkBundle);
      }
    } catch (e) {}
    try {
      const res = await fetch("/api/state", { cache: "no-store" });
      if (res.ok) {
        const srv = await res.json();
        if (srv && Object.keys(srv).length) {
          _memState = normalizePersonModeState({ ...defaultState(), ..._readLocal(), ...srv });
          try { localStorage.setItem(STORE_KEY, JSON.stringify(_memState)); } catch (e) {}
        }
      }
    } catch (e) {}
    const cur = this.get();
    if (!CHAR_LABELS[cur.charMode]) {
      _memState = { ...cur, charMode: DEFAULT_CHAR_MODE };
    }
    updateSidebarLoadout();
    return this.get();
  },
  getComfyUrl() {
    return STUDIO_COMFY_URL || "http://127.0.0.1:8188";
  },
  getComfyWsUrl(clientId) {
    const base = this.getComfyUrl();
    const wsBase = base.replace(/^https:\/\//i, "wss://").replace(/^http:\/\//i, "ws://");
    return `${wsBase}/ws?clientId=${encodeURIComponent(clientId || "")}`;
  },
  getContentFilter() {
    if (STUDIO_PACK_CAPS.loaded && !STUDIO_PACK_CAPS.enablesNsfwFilter) return "sfw";
    const f = this.get().contentFilter || "all";
    return (f === "sfw" || f === "nsfw") ? f : "all";
  },
  matchesContentFilter(isNsfw) {
    const f = this.getContentFilter();
    if (f === "sfw") return !isNsfw;
    if (f === "nsfw") return !!isNsfw;
    return true;
  },
  getWardrobeTags() {
    return Object.values(this.get().selectedWardrobe || {}).map(x => x.tags).filter(Boolean).join(", ");
  },
  getWardrobeNames() {
    return Object.values(this.get().selectedWardrobe || {}).map(x => x.name);
  },
  getSecondWardrobeTags() {
    const st = this.get();
    if ((st.personMode || "solo") === "solo") return "";
    return Object.values(st.secondWardrobe || {}).map(x => x.tags).filter(Boolean).join(", ");
  },
  getSecondWardrobeNames() {
    return Object.values(this.get().secondWardrobe || {}).map(x => x.name);
  },
  getSecondCharExtraTags() {
    const st = this.get();
    if ((st.personMode || "solo") === "solo") return "";
    return (st.secondCharNote && String(st.secondCharNote).trim()) ? String(st.secondCharNote).trim() : "";
  },
  orientDuoAnchors(text, st = this.get()) {
    if (st.personMode !== 'duo' || !text) return text;
    // Only rotate complete spatial tags. Keep prose, clothing and custom tags intact.
    const vertical = st.dualRegionalSplit !== false && st.regionalAxis === 'tb';
    const positions = vertical
      ? {'on left':'at top', 'on right':'at bottom'}
      : {'at top':'on left', 'at bottom':'on right'};
    return text.replace(/(^|,)(\s*(?:girl|boy) )(on left|on right|at top|at bottom)(?=\s*(?:,|$))/g,
      (tag, comma, role, pos) => comma + role + (positions[pos] || pos));
  },
  getSecondCharSide() {
    const st = this.get();
    if ((st.personMode || "solo") === "solo") return "";
    return (["left", "right", "front", "back"].includes(st.secondCharSide)) ? st.secondCharSide : "";
  },
  getPoseTags() {
    return Object.values(this.get().selectedPoses || {}).map(x => x.tags).filter(Boolean).join(", ");
  },
  getPoseNames() {
    return Object.values(this.get().selectedPoses || {}).map(x => x.name);
  },
  getPoseSkeletonFile() {
    const found = Object.values(this.get().selectedPoses || {}).find(x => x.skeleton_file);
    return found ? found.skeleton_file : "";
  },
  getPoseAtlasThumb() {
    const found = Object.values(this.get().selectedPoses || {}).find(x => x.atlas_thumb);
    return found ? found.atlas_thumb : "";
  },
  getSceneTags() {
    const st = this.get();
    const baseTags = (st.selectedScene && st.selectedScene.tags) || "";
    const envTags = buildStudioSceneEnvTags(st.sceneEnv);
    const out = [];
    const seen = new Set();
    [baseTags, envTags].forEach(seg => {
      String(seg || "").split(",").map(s => s.trim()).filter(Boolean).forEach(tok => {
        const k = tok.toLowerCase();
        if (!seen.has(k)) { seen.add(k); out.push(tok); }
      });
    });
    return out.join(", ");
  },
  getSceneDisplayName() {
    const st = this.get();
    const baseName = (st.selectedScene && st.selectedScene.name) || "";
    const envLabel = buildStudioSceneEnvLabel(st.sceneEnv);
    if (baseName && envLabel) return `${baseName} · ${envLabel}`;
    if (baseName) return baseName;
    if (envLabel) return `✨ 环境微调(${envLabel})`;
    return "";
  },
  buildComposedCharHeader() {
    const st = this.get();
    const pm = st.personMode || "solo";
    const effPm = resolveEffectivePersonMode(pm, st.duoGender || "auto", st.charMode, st.secondCharMode);
    const primHdr = CHAR_HEADERS[st.charMode] || CHAR_HEADERS[DEFAULT_CHAR_MODE] || "";
    if (effPm === "solo") return primHdr;
    if (st.charMode === "scenery" && !st.secondCharMode) return primHdr;

    const out = [];
    const seen = new Set();
    const addTok = (tok) => {
      const s = String(tok || "").trim();
      if (!s) return;
      const k = s.toLowerCase();
      if (!seen.has(k)) { seen.add(k); out.push(s); }
    };
    const primToks = primHdr.split(",").map(s => s.trim()).filter(Boolean);
    const qualToks = primToks.filter(t => _STUDIO_QUALITY_LOW.has(t.toLowerCase()));
    (qualToks.length ? qualToks : ["masterpiece", "best quality", "newest", "absurdres", "highres"]).forEach(addTok);
    const dynCountTag = resolvePersonCountTags(effPm, st.charMode, st.secondCharMode, st.duoGender || "auto");
    if (dynCountTag) dynCountTag.split(",").forEach(addTok);
    primToks.forEach(t => {
      const low = t.toLowerCase();
      if (!_STUDIO_QUALITY_LOW.has(low) && !_STUDIO_COUNT_LOW.has(low)) addTok(t);
    });
    const secId = st.secondCharMode || "";
    if (secId && secId !== st.charMode && secId !== "scenery" && secId !== "general") {
      const secHdr = CHAR_HEADERS[secId] || "";
      secHdr.split(",").forEach(t => {
        const s = t.trim();
        const low = s.toLowerCase();
        if (s && !_STUDIO_QUALITY_LOW.has(low) && !_STUDIO_COUNT_LOW.has(low)) addTok(s);
      });
    }
    return out.join(", ");
  },
  async autoSyncPrompt(opts = {}) {
    const st = this.get();
    const cur = (st.currentPrompt || "").trim();
    if (!cur) return null;
    try {
      const res = await fetch("/api/sync_prompt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          current_prompt: cur,
          mode: st.charMode || DEFAULT_CHAR_MODE,
          person_mode: st.personMode || "solo",
          duo_gender: st.duoGender || "auto",
          second_char_mode: st.secondCharMode || "",
          prev_mode: opts.prevMode || "",
          prev_second_char_mode: opts.prevSecondCharMode || "",
          second_wardrobe_tags: this.getSecondWardrobeTags(),
          second_char_extra: this.getSecondCharExtraTags(),
          second_char_side: this.getSecondCharSide(),
          style_preset: st.selectedStyleId || "twitter_cel_crisp",
          wardrobe_tags: this.getWardrobeTags(),
          swap_clothes: !!opts.swapClothes,
          swap_scene: !!opts.swapScene,
          scene_tags: this.getSceneTags(),
          prev_scene_tags: opts.prevSceneTags || "",
        }),
      });
      const d = await res.json();
      if (d?.result) d.result = this.orientDuoAnchors(d.result);
      if (d && d.result && d.result !== cur) {
        const stack = Array.isArray(st.versionStack) ? [...st.versionStack] : [cur];
        if (!stack.length || stack[stack.length - 1] !== d.result) stack.push(d.result);
        const trimmed = stack.slice(-15);
        this.set({ currentPrompt: d.result, versionStack: trimmed });
        return d.result;
      }
    } catch (e) {}
    return null;
  },
};
StudioStore.ready = StudioStore.syncFromServer();

function showToast(msg) {
  let el = document.getElementById("studioToast");
  if (!el) {
    el = document.createElement("div");
    el.id = "studioToast";
    el.className = "toast";
    document.body.appendChild(el);
  }
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.remove("show"), 2400);
}

function _cleanDisplayCatName(name) {
  return String(name || "").replace(/^\d+[A-Za-z]?[_\-\s]+/, "").trim() || String(name || "");
}

function togglePrivacyBlur() {
  const next = localStorage.getItem("studio_blur_all") === "1" ? "0" : "1";
  localStorage.setItem("studio_blur_all", next);
  document.documentElement.classList.toggle("blur-all-media", next === "1");
  showToast(next === "1" ? "已开启防社死毛玻璃 (Alt+B)" : "已关闭防社死毛玻璃");
}

function updateSidebarLoadout() {
  const box = document.getElementById("sidebarLoadoutBody");
  if (!box) return;
  const st = StudioStore.get();
  const allW = Object.values(st.selectedWardrobe || {}).filter(Boolean);
  const wNames = allW.filter(x => x.catId !== "14_hand_gestures").map(x => x.name);
  const handNames = allW.filter(x => x.catId === "14_hand_gestures").map(x => x.name);
  const pNames = [...StudioStore.getPoseNames(), ...handNames];
  const skel = StudioStore.getPoseSkeletonFile();
  const atlasTh = StudioStore.getPoseAtlasThumb();
  const charFull = CHAR_LABELS[st.charMode] || st.charMode || "";
  const charShort = charFull.replace(/（.*?）/g, "");
  const wStr = wNames.length ? wNames.join(" + ") : "未选";
  const poseTag = atlasTh ? " 🧊" : (skel ? " 🦴" : "");
  const pStr = pNames.length ? (pNames.join(" + ") + poseTag) : "未选";
  const scStr = StudioStore.getSceneDisplayName() || "未选";
  const sStr = st.selectedStyleName || st.selectedStyleId || "";
  const isMulti = (st.personMode || "solo") !== "solo";
  const secNames = StudioStore.getSecondWardrobeNames();
  const secCharFull = st.secondCharMode ? (CHAR_LABELS[st.secondCharMode] || st.secondCharMode) : "自由发挥";
  const secCharShort = secCharFull.replace(/（.*?）/g, "");
  const secSummary = secNames.length ? `${secCharShort} · ${secNames.join(" + ")}` : secCharShort;
  box.innerHTML = `
    <div class="loadout-row"><span>角色</span><b title="${escapeHtml(charFull)}">${escapeHtml(charShort)}</b></div>
    ${isMulti ? `<div class="loadout-row"><span>副角</span><b title="${escapeHtml(secSummary)}" style="color:#d8b4fe;">${escapeHtml(secSummary)}</b></div>` : ""}
    <div class="loadout-row"><span>服设</span><b title="${escapeHtml(wStr)}">${escapeHtml(wStr)}</b></div>
    <div class="loadout-row"><span>姿势</span><b title="${escapeHtml(pStr)}">${escapeHtml(pStr)}</b></div>
    <div class="loadout-row"><span>场景</span><b title="${escapeHtml(scStr)}">${escapeHtml(scStr)}</b></div>
    <div class="loadout-row"><span>画风</span><b title="${escapeHtml(sStr)}">${escapeHtml(sStr)}</b></div>
  `;
}

const STUDIO_NAV_SVGS = {
  home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1v-9.5z"/></svg>',
  workbench: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v18M3 15h6"/></svg>',
  composer: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M4 7a2 2 0 0 1 2-2h3a2 2 0 1 1 4 0h3a2 2 0 0 1 2 2v3a2 2 0 1 1 0 4v3a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-3a2 2 0 1 0 0-4V7z"/></svg>',
  gallery: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 15l-5-5L5 20"/></svg>',
  characters: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="8" r="4"/><path d="M4 20c0-3.5 3.6-6 8-6s8 2.5 8 6"/></svg>',
  wardrobe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M9 4l3 2 3-2 5 3-2 4-2-1v10H8V10l-2 1-2-4 5-3z"/></svg>',
  poses: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="5" r="2"/><path d="M12 7v6l-4 7M12 13l4 7M7 10l5 1 5-1"/></svg>',
  styles: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="9"/><circle cx="9" cy="10" r="1"/><circle cx="13" cy="8" r="1"/><circle cx="16" cy="11" r="1"/><path d="M14.5 16a2.5 2.5 0 0 1 0-5h4.5"/></svg>',
  manga: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 10h18M12 10v11M9 3v7"/></svg>',
  dlc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M12 2l3 3h4v4l3 3-3 3v4h-4l-3 3-3-3H5v-4l-3-3 3-3V5h4l3-3z"/><circle cx="12" cy="12" r="3"/></svg>',
};

let _studioHealthFetchPromise = null;
function _fetchStudioHealthShared() {
  if (_studioHealthFetchPromise) return _studioHealthFetchPromise;
  const run = () => fetch("/api/health", { cache: "no-store" }).then(r => {
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  });
  _studioHealthFetchPromise = run().catch(() => new Promise(res => setTimeout(res, 350)).then(run)).catch(() => null);
  setTimeout(() => { _studioHealthFetchPromise = null; }, 4000);
  return _studioHealthFetchPromise;
}

function _hydrateNavCountsFromHealth(d) {
  if (!d || !d.counts) return;
  const map = {
    characters: d.counts.characters,
    wardrobe: d.counts.wardrobe,
    poses: d.counts.poses,
    styles: d.counts.styles,
  };
  document.querySelectorAll("[data-nav-cnt]").forEach(el => {
    const k = el.getAttribute("data-nav-cnt");
    if (k && map[k] != null) el.textContent = map[k];
  });
}

const STUDIO_SIDEBAR_OPEN_KEY = "studio_sidebar_open";
let _agyCurrentPageKey = "";

function _getInitialSidebarOpen() {
  try {
    const saved = localStorage.getItem(STUDIO_SIDEBAR_OPEN_KEY);
    if (saved === "1") return true;
    if (saved === "0") return false;
  } catch {}
  return (typeof window !== "undefined" ? window.innerWidth >= 1280 : true);
}

const _AGY_SVGS = {
  panelOpen: `<svg viewBox="0 0 24 24" fill="none"><rect x="3" y="4" width="18" height="16" rx="2.5" stroke="currentColor" stroke-width="1.8"/><path d="M4.5 4.5H9.2V19.5H4.5A1.5 1.5 0 0 1 3 18V6A1.5 1.5 0 0 1 4.5 4.5Z" fill="currentColor"/></svg>`,
  panelClosed: `<svg viewBox="0 0 24 24" fill="none"><rect x="3" y="4" width="18" height="16" rx="2.5" stroke="currentColor" stroke-width="1.8"/><line x1="9.2" y1="4.5" x2="9.2" y2="19.5" stroke="currentColor" stroke-width="1.8"/></svg>`,
  back: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/></svg>`,
  forward: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>`,
  search: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><line x1="20" y1="20" x2="16.2" y2="16.2"/></svg>`,
  phone: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2.5" width="12" height="19" rx="2.5"/><line x1="10.5" y1="18" x2="13.5" y2="18"/></svg>`,
};

const _AGY_PAGE_LABELS = {
  home: "工作室总览",
  workbench: "出图工作台",
  composer: "积木调配台",
  gallery: "历史出图画廊",
  characters: "角色预设馆",
  wardrobe: "服设衣柜馆",
  poses: "姿势与骨架库",
  styles: "画风与配方馆",
  manga_studio: "漫画工坊",
};

const STUDIO_UI_ZOOM_KEY = "studio_ui_zoom";
const _STUDIO_UI_ZOOM_STOPS = [0.75, 0.85, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.5];

window.StudioUiScale = (function () {
  let _currentZoom = 1;
  let _resizeTimer = null;
  let _lastWheelTs = 0;
  let _isDraggingSlider = false;

  function _isMangaPage() {
    try {
      if (document.querySelector(".manga-topbar-left")) return true;
      if (document.body && document.body.classList.contains("manga-body")) return true;
      if (typeof location !== "undefined" && /\/manga\.html(?:$|[?#])/i.test(String(location.pathname || ""))) return true;
    } catch {}
    return false;
  }

  function _isMobilePage() {
    try {
      if (document.documentElement && document.documentElement.dataset && document.documentElement.dataset.mobilePage === "1") return true;
      if (typeof location !== "undefined" && /\/mobile\.html(?:$|[?#])/i.test(String(location.pathname || ""))) return true;
    } catch {}
    return false;
  }

  function _nearestStopIndex(z) {
    let bestIdx = 3; // 1.0
    let bestDist = Infinity;
    for (let i = 0; i < _STUDIO_UI_ZOOM_STOPS.length; i++) {
      const d = Math.abs(_STUDIO_UI_ZOOM_STOPS[i] - z);
      if (d < bestDist) {
        bestDist = d;
        bestIdx = i;
      }
    }
    return bestIdx;
  }

  function getMode() {
    try {
      const raw = String(localStorage.getItem(STUDIO_UI_ZOOM_KEY) || "auto").trim();
      if (raw === "auto") return "auto";
      const n = parseFloat(raw);
      if (Number.isFinite(n) && n >= 0.75 && n <= 1.5) return String(Math.round(n * 100) / 100);
      return "auto";
    } catch {
      return "auto";
    }
  }

  function _measureBaseViewportWidth() {
    if (typeof window === "undefined") return 1440;
    const html = document.documentElement;
    if (!html || !html.style.zoom) return window.innerWidth || (html ? html.clientWidth : 1440) || 1440;
    const prev = html.style.zoom;
    html.style.zoom = "";
    const vw = window.innerWidth || html.clientWidth || 1440;
    html.style.zoom = prev;
    return vw;
  }

  function resolveZoom(mode) {
    const m = mode || getMode();
    if (m !== "auto") {
      const n = parseFloat(m);
      return Number.isFinite(n) ? Math.max(0.75, Math.min(1.5, Math.round(n * 100) / 100)) : 1;
    }
    if (_isMangaPage()) return 1;
    const vw = _measureBaseViewportWidth();
    if (vw >= 2800) return 1.5;
    if (vw >= 2300) return 1.3;
    if (vw >= 1920) return 1.1;
    return 1;
  }

  function _formatLabel(mode, z) {
    const pct = Math.round(z * 100) + "%";
    if (mode === "auto") return z === 1 ? "A·100%" : ("A·" + pct);
    return pct;
  }

  function _syncButton(mode, z) {
    const btn = (typeof document !== "undefined") ? document.getElementById("agyZoomToggle") : null;
    if (!btn) return;
    const pct = Math.round(z * 100) + "%";
    btn.textContent = _formatLabel(mode, z);
    btn.classList.toggle("is-scaled", mode !== "auto" || z !== 1);
    btn.setAttribute("data-zoom-mode", mode);
    btn.title = mode === "auto"
      ? `界面缩放：自动 (${pct}) · 点击拖动挡位 / Ctrl+滚轮 / Ctrl +/-`
      : `界面缩放：${pct} · 点击拖动挡位 / Ctrl+滚轮 / Ctrl +/-`;
  }

  function _previewPopoverUi(z, mode) {
    const pop = (typeof document !== "undefined") ? document.getElementById("agyZoomPopover") : null;
    if (!pop) return;
    const idx = _nearestStopIndex(z);
    const stopVal = _STUDIO_UI_ZOOM_STOPS[idx];
    const pctText = Math.round(z * 100) + "%";
    const fillPct = ((idx / (_STUDIO_UI_ZOOM_STOPS.length - 1)) * 100).toFixed(1) + "%";
    const valEl = document.getElementById("agyZoomPopVal");
    if (valEl) valEl.textContent = pctText;
    const slider = document.getElementById("agyZoomSlider");
    if (slider) {
      if (!_isDraggingSlider || Number(slider.value) !== idx) slider.value = String(idx);
      slider.style.setProperty("--pct", fillPct);
    }
    const autoBtn = document.getElementById("agyZoomAutoBtn");
    if (autoBtn) autoBtn.classList.toggle("active", mode === "auto");
    pop.querySelectorAll(".agy-zoom-tick[data-zoom]").forEach((el) => {
      const tz = parseFloat(el.getAttribute("data-zoom") || "1");
      el.classList.toggle("active", Math.abs(tz - stopVal) < 0.005);
    });
  }

  function _positionPopover() {
    const pop = document.getElementById("agyZoomPopover");
    const btn = document.getElementById("agyZoomToggle");
    if (!pop || !pop.classList.contains("open") || !btn) return;
    const z = _currentZoom || 1;
    const r = btn.getBoundingClientRect();
    const vw = window.innerWidth / z;
    const left = Math.max(10, Math.min(vw - 270, r.left / z));
    const top = Math.max(40, r.bottom / z + 6);
    pop.style.left = Math.round(left) + "px";
    pop.style.top = Math.round(top) + "px";
  }

  function _ensurePopover() {
    if (typeof document === "undefined") return null;
    let pop = document.getElementById("agyZoomPopover");
    if (pop) return pop;
    pop = document.createElement("div");
    pop.id = "agyZoomPopover";
    pop.className = "agy-zoom-popover";
    pop.setAttribute("data-i18n-ignore", "1");
    pop.onclick = (e) => { if (e) e.stopPropagation(); };
    pop.innerHTML = `
      <div class="agy-zoom-pop-head">
        <span class="agy-zoom-pop-title">界面缩放</span>
        <span class="agy-zoom-pop-val" id="agyZoomPopVal">100%</span>
        <div class="agy-zoom-pop-actions">
          <button type="button" class="agy-zoom-chip" id="agyZoomAutoBtn" onclick="StudioUiScale.setMode(StudioUiScale.getMode()==='auto'?String(StudioUiScale.getZoom()):'auto', true)">自动</button>
          <button type="button" class="agy-zoom-chip" onclick="StudioUiScale.setMode('1', true)">复位</button>
        </div>
      </div>
      <div class="agy-zoom-slider-row">
        <button type="button" class="agy-zoom-step-btn" onclick="StudioUiScale.step(-1, false)" title="缩小一档 (Ctrl+-)" aria-label="缩小">−</button>
        <input type="range" class="agy-zoom-slider" id="agyZoomSlider" min="0" max="${_STUDIO_UI_ZOOM_STOPS.length - 1}" step="1" value="3" aria-label="缩放挡位滑块" />
        <button type="button" class="agy-zoom-step-btn" onclick="StudioUiScale.step(1, false)" title="放大一档 (Ctrl+=)" aria-label="放大">+</button>
      </div>
      <div class="agy-zoom-ticks">
        <button type="button" class="agy-zoom-tick" data-zoom="0.75" onclick="StudioUiScale.setMode('0.75', false)">75%</button>
        <button type="button" class="agy-zoom-tick" data-zoom="0.85" onclick="StudioUiScale.setMode('0.85', false)">85%</button>
        <button type="button" class="agy-zoom-tick" data-zoom="1" onclick="StudioUiScale.setMode('1', false)">100%</button>
        <button type="button" class="agy-zoom-tick" data-zoom="1.3" onclick="StudioUiScale.setMode('1.3', false)">130%</button>
        <button type="button" class="agy-zoom-tick" data-zoom="1.5" onclick="StudioUiScale.setMode('1.5', false)">150%</button>
      </div>
      <div class="agy-zoom-pop-hint">Ctrl +/- · Ctrl + 滚轮 · Ctrl + 0 复位</div>`;
    document.body.appendChild(pop);

    const slider = document.getElementById("agyZoomSlider");
    if (slider) {
      slider.addEventListener("pointerdown", () => { _isDraggingSlider = true; });
      const endDrag = () => { _isDraggingSlider = false; };
      window.addEventListener("pointerup", endDrag);
      window.addEventListener("pointercancel", endDrag);
      slider.addEventListener("input", () => {
        const idx = Math.max(0, Math.min(_STUDIO_UI_ZOOM_STOPS.length - 1, parseInt(slider.value || "3", 10) || 0));
        const previewZ = _STUDIO_UI_ZOOM_STOPS[idx];
        _previewPopoverUi(previewZ, String(previewZ));
      });
      slider.addEventListener("change", () => {
        _isDraggingSlider = false;
        const idx = Math.max(0, Math.min(_STUDIO_UI_ZOOM_STOPS.length - 1, parseInt(slider.value || "3", 10) || 0));
        setMode(String(_STUDIO_UI_ZOOM_STOPS[idx]), false);
        _positionPopover();
      });
    }
    return pop;
  }

  function closePopover() {
    const pop = (typeof document !== "undefined") ? document.getElementById("agyZoomPopover") : null;
    if (pop) pop.classList.remove("open");
  }

  function togglePopover(force) {
    const pop = _ensurePopover();
    if (!pop) return;
    const next = (typeof force === "boolean") ? force : !pop.classList.contains("open");
    if (next) {
      _previewPopoverUi(_currentZoom, getMode());
      pop.classList.add("open");
      _positionPopover();
    } else {
      pop.classList.remove("open");
    }
  }

  function apply() {
    if (_isMobilePage()) {
      _currentZoom = 1;
      if (typeof document !== "undefined" && document.documentElement) {
        if (document.documentElement.style.zoom) document.documentElement.style.zoom = "";
        document.documentElement.style.setProperty("--studio-ui-zoom", "1");
      }
      return 1;
    }
    const mode = getMode();
    const z = resolveZoom(mode);
    _currentZoom = z;
    if (typeof document !== "undefined" && document.documentElement) {
      const html = document.documentElement;
      const targetZoom = z === 1 ? "" : String(z);
      if (html.style.zoom !== targetZoom) html.style.zoom = targetZoom;
      html.style.setProperty("--studio-ui-zoom", String(z));
    }
    _syncButton(mode, z);
    _previewPopoverUi(z, mode);
    _positionPopover();
    try {
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("studio-ui-zoom-change", { detail: { mode, zoom: z } }));
      }
    } catch {}
    return z;
  }

  function setMode(mode, notify) {
    const raw = String(mode || "auto").trim();
    let m = "auto";
    if (raw !== "auto") {
      const n = parseFloat(raw);
      m = Number.isFinite(n) ? String(Math.max(0.75, Math.min(1.5, Math.round(n * 100) / 100))) : "auto";
    }
    try { localStorage.setItem(STUDIO_UI_ZOOM_KEY, m); } catch {}
    const z = apply();
    if (notify && typeof showToast === "function") {
      const pct = Math.round(z * 100) + "%";
      showToast(m === "auto" ? `界面缩放：自动 (${pct})` : `界面缩放：${pct}`);
    }
    return z;
  }

  function step(delta, notify) {
    const d = delta >= 0 ? 1 : -1;
    const curIdx = _nearestStopIndex(_currentZoom);
    const nextIdx = Math.max(0, Math.min(_STUDIO_UI_ZOOM_STOPS.length - 1, curIdx + d));
    return setMode(String(_STUDIO_UI_ZOOM_STOPS[nextIdx]), notify);
  }

  if (typeof window !== "undefined") {
    apply();
    window.addEventListener("resize", () => {
      if (_isMobilePage()) return;
      if (getMode() === "auto") {
        clearTimeout(_resizeTimer);
        _resizeTimer = setTimeout(() => apply(), 140);
      } else {
        _positionPopover();
      }
    });
    window.addEventListener("storage", (ev) => {
      if (_isMobilePage()) return;
      if (ev && ev.key === STUDIO_UI_ZOOM_KEY) apply();
    });
    document.addEventListener("click", (e) => {
      const pop = document.getElementById("agyZoomPopover");
      const btn = document.getElementById("agyZoomToggle");
      if (!pop || !pop.classList.contains("open")) return;
      if (pop.contains(e.target) || (btn && btn.contains(e.target))) return;
      pop.classList.remove("open");
    });
    window.addEventListener("keydown", (e) => {
      if (_isMobilePage()) return;
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      const k = e.key;
      const code = e.code;
      if (k === "+" || k === "=" || code === "Equal" || code === "NumpadAdd") {
        e.preventDefault();
        step(1, true);
      } else if (k === "-" || k === "_" || code === "Minus" || code === "NumpadSubtract") {
        e.preventDefault();
        step(-1, true);
      } else if (k === "0" || code === "Digit0" || code === "Numpad0") {
        e.preventDefault();
        setMode("1", true);
      }
    });
    window.addEventListener("wheel", (e) => {
      if (_isMobilePage()) return;
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      if (_isMangaPage()) return;
      e.preventDefault();
      const now = Date.now();
      if (now - _lastWheelTs < 140) return;
      if (Math.abs(e.deltaY) < 1) return;
      _lastWheelTs = now;
      step(e.deltaY < 0 ? 1 : -1, true);
    }, { passive: false });
  }

  return {
    getStops: () => _STUDIO_UI_ZOOM_STOPS.slice(),
    getZoom: () => _currentZoom,
    getMode,
    apply,
    setMode,
    step,
    togglePopover,
    closePopover,
    _buttonLabel: () => _formatLabel(getMode(), _currentZoom),
  };
})();

function _buildAgyNavClusterHtml() {
  const _lang = (typeof window !== "undefined" && window.StudioI18n && typeof window.StudioI18n.getLang === "function")
    ? window.StudioI18n.getLang()
    : (function () { try { return localStorage.getItem("studio_lang") || "zh"; } catch { return "zh"; } })();
  const _langLbl = _lang === "ja" ? "日" : (_lang === "en" ? "EN" : "中");
  const _zoomLbl = (typeof window !== "undefined" && window.StudioUiScale) ? window.StudioUiScale._buttonLabel() : "A·100%";
  return `
    <div class="agy-nav-cluster" id="agyNavCluster">
      <a class="agy-btn agy-logo" href="/index.html" title="工作室总览 · ${STUDIO_TITLE}" aria-label="工作室总览" style="padding:1px;"><img src="/static/brand/xingying_logo_v2_favicon.svg" alt="星映" style="width:28px;height:28px;display:block;border-radius:50%;box-shadow:0 0 0 1px rgba(240,210,131,0.34),0 0 10px rgba(240,210,131,0.18);" /></a>
      <button type="button" class="agy-btn agy-sb-toggle" id="agySidebarToggle" onclick="event.stopPropagation();toggleStudioSidebar()" title="展开 / 收起导航侧栏 (Ctrl+\\)" aria-label="展开或收起导航侧栏"></button>
      <button type="button" class="agy-btn" onclick="history.back()" title="返回上一页 (Alt+←)" aria-label="返回上一页">${_AGY_SVGS.back}</button>
      <button type="button" class="agy-btn" onclick="history.forward()" title="前进下一页 (Alt+→)" aria-label="前进下一页">${_AGY_SVGS.forward}</button>
      <button type="button" class="agy-btn" onclick="openGlobalSearch()" title="全局快搜页面与资产 (Ctrl+K)" aria-label="全局快搜">${_AGY_SVGS.search}</button>
      <button type="button" class="agy-btn agy-lang-btn" id="agyLangToggle" data-i18n-ignore="1" data-lang="${_lang}" onclick="event.stopPropagation();if(window.StudioI18n)StudioI18n.cycleLang();" title="切换语言 / Switch Language (中文 · EN · 日本語)" aria-label="Switch Language">${_langLbl}</button>
      <button type="button" class="agy-btn agy-lang-btn agy-zoom-btn" id="agyZoomToggle" data-i18n-ignore="1" onclick="event.stopPropagation();if(window.StudioUiScale)StudioUiScale.togglePopover();" title="界面缩放 · 点击拖动挡位 / Ctrl+滚轮 / Ctrl +/-" aria-label="UI Scale">${_zoomLbl}</button>
      <button type="button" class="agy-btn agy-btn-wip" id="agyMobileRemoteBtn" onclick="event.stopPropagation();openMobileRemoteModal();" title="手机端连接（测试中 · 暂时不可用）" aria-label="手机端连接（测试中 · 暂时不可用）">${_AGY_SVGS.phone}</button>
    </div>`;
}

function _ensureAgyBackdrop() {
  if (document.getElementById("agySbBackdrop")) return;
  const bd = document.createElement("div");
  bd.id = "agySbBackdrop";
  bd.className = "agy-sb-backdrop";
  bd.onclick = (e) => { if (e) e.stopPropagation(); toggleStudioSidebar(false); };
  document.body.appendChild(bd);
}

function _syncAgySidebarUI(isOpen) {
  const open = !!isOpen;
  document.body.classList.toggle("sidebar-open", open);
  const btn = document.getElementById("agySidebarToggle");
  if (!btn) return;
  btn.classList.toggle("is-open", open);
  btn.innerHTML = open ? _AGY_SVGS.panelOpen : _AGY_SVGS.panelClosed;
  btn.title = open ? "收起导航侧栏 (Ctrl+\\)" : "展开导航侧栏 (Ctrl+\\)";
  btn.setAttribute("aria-expanded", open ? "true" : "false");
}

function toggleStudioSidebar(forceState) {
  const next = (typeof forceState === "boolean")
    ? forceState
    : !document.body.classList.contains("sidebar-open");
  try { localStorage.setItem(STUDIO_SIDEBAR_OPEN_KEY, next ? "1" : "0"); } catch {}
  _syncAgySidebarUI(next);
  try { window.dispatchEvent(new CustomEvent("studio-sidebar-change", { detail: { open: next } })); } catch {}
}

function _mountAgyClusterIntoTopbar(containerEl) {
  if (!containerEl || containerEl.querySelector("#agyNavCluster")) return;
  const frag = document.createElement("template");
  frag.innerHTML = _buildAgyNavClusterHtml() + `<span class="agy-topbar-sep" aria-hidden="true"></span>`;
  containerEl.insertBefore(frag.content, containerEl.firstChild);
}

function renderSidebar(activeKey) {
  const host = document.getElementById("sidebarMount");
  if (!host) return;
  _agyCurrentPageKey = activeKey || "";
  const mangaLeft = document.querySelector(".manga-topbar-left");
  const initOpen = _getInitialSidebarOpen();

  if (mangaLeft) {
    document.body.classList.add("sidebar-overlay");
    document.documentElement.style.setProperty("--agy-topbar-h", "52px");
    _mountAgyClusterIntoTopbar(mangaLeft);
  } else {
    document.body.classList.remove("sidebar-overlay");
    let topbar = document.getElementById("agyTopbar");
    if (!topbar) {
      topbar = document.createElement("header");
      topbar.id = "agyTopbar";
      topbar.className = "agy-topbar";
      document.body.insertBefore(topbar, document.body.firstChild);
    }
    const pageLbl = _AGY_PAGE_LABELS[activeKey] || STUDIO_TITLE;
    topbar.innerHTML = `
      <div class="agy-topbar-left">
        ${_buildAgyNavClusterHtml()}
        <span class="agy-topbar-sep" aria-hidden="true"></span>
        <span class="agy-page-crumb">${escapeHtml(STUDIO_TITLE)} · ${escapeHtml(pageLbl)}</span>
      </div>
      <div class="agy-topbar-right" id="agyTopbarRight"></div>`;
  }
  if (window.StudioUiScale && typeof window.StudioUiScale.apply === "function") {
    window.StudioUiScale.apply();
  }

  const item = (key, href, label, badgeHtml = "") => `
    <a class="nav-item ${activeKey === key ? 'active' : ''}" href="${href}" title="${label}">
      <span class="nav-ico">${STUDIO_NAV_SVGS[key] || ''}</span>
      <span class="nav-lbl">${label}</span>
      ${badgeHtml}
    </a>`;
  host.innerHTML = `
    <aside class="sidebar">
      <div class="nav-section-label">主工作区</div>
      ${item('home', '/index.html', '工作室总览')}
      ${item('workbench', '/workbench.html', '出图工作台', '<span class="nav-badge">核心</span>')}
      ${item('composer', '/composer.html', '积木调配台', '<span class="nav-badge">Scratch</span>')}
      ${item('gallery', '/gallery.html', '历史出图画廊')}

      <div class="nav-section-sep"></div>
      <div class="nav-section-label" style="padding-top:4px;">资产库</div>
      ${item('characters', '/assets/characters.html', '角色预设馆', '<span class="nav-badge" id="navCntChars" data-nav-cnt="characters">-</span>')}
      ${item('wardrobe', '/assets/wardrobe.html', '服设衣柜馆', '<span class="nav-badge" id="navCntWardrobe" data-nav-cnt="wardrobe">-</span>')}
      ${item('poses', '/assets/poses.html', '姿势与骨架库', '<span class="nav-badge" id="navCntPoses" data-nav-cnt="poses">-</span>')}
      ${item('styles', '/assets/styles.html', '画风与配方馆', '<span class="nav-badge" id="navCntStyles" data-nav-cnt="styles">-</span>')}

      <div id="sidebarDlcSlot"></div>

      <div class="nav-section-sep"></div>
      <button type="button" class="nav-item" onclick="togglePrivacyBlur()" title="老板键防社死毛玻璃 (Alt+B)" style="width:100%;text-align:left;cursor:pointer;">
        <span class="nav-ico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/></svg></span>
        <span class="nav-lbl">老板键防社死</span>
        <span class="nav-badge">Alt+B</span>
      </button>

      <div class="sidebar-loadout">
        <div class="loadout-title">
          <span>⚡ 当前已装配</span>
          <a href="/workbench.html" id="sidebarRenderLink" style="color:var(--blue);text-decoration:none;font-size:11px;">去出图 →</a>
        </div>
        <div id="sidebarLoadoutBody"></div>
        <div id="sidebarCfRow" style="margin-top:8px;padding-top:7px;border-top:1px solid rgba(255,255,255,0.07);display:flex;align-items:center;justify-content:space-between;gap:6px;">
          <span style="font-size:10.5px;color:#8fa0be;">内容分级</span>
          <div id="sidebarCfSeg" style="display:inline-flex;gap:2px;background:#0b0f18;padding:2px;border-radius:7px;border:1px solid rgba(255,255,255,0.09);">
            <button data-cf="sfw" onclick="setGlobalContentFilter('sfw')" style="border:none;border-radius:5px;padding:2px 6px;font-size:10.5px;font-weight:600;cursor:pointer;">安全</button>
            <button data-cf="all" onclick="setGlobalContentFilter('all')" style="border:none;border-radius:5px;padding:2px 6px;font-size:10.5px;font-weight:600;cursor:pointer;">全显</button>
            <button data-cf="nsfw" onclick="setGlobalContentFilter('nsfw')" style="border:none;border-radius:5px;padding:2px 6px;font-size:10.5px;font-weight:600;cursor:pointer;">NSFW</button>
          </div>
        </div>
      </div>

      <div id="sidebarUpdateSlot" style="margin-top:8px;"></div>
    </aside>
  `;
  _ensureAgyBackdrop();
  _syncAgySidebarUI(initOpen);
  if (window.StudioI18n && typeof window.StudioI18n.apply === "function") {
    window.StudioI18n.apply();
  }
  if (typeof requestAnimationFrame === "function") {
    requestAnimationFrame(() => document.body.classList.add("sidebar-ready"));
  } else {
    document.body.classList.add("sidebar-ready");
  }
  updateSidebarLoadout();
  _syncSidebarCfUI();
  _renderDlcNavSlots(activeKey);
  _fetchStudioHealthShared().then(d => { if (d) _hydrateNavCountsFromHealth(d); });
  fetch("/api/comfy/active", { cache: "no-store" }).then(r => r.json()).then(d => {
    const rl = document.getElementById("sidebarRenderLink");
    if (rl && d && d.active) {
      rl.textContent = "🟢 后台出图中 →";
      rl.style.color = "#34d399";
      rl.style.fontWeight = "600";
    }
  }).catch(() => {});
  _checkStudioUpdate();
}

let _lastSidebarActiveKey = "";

function _renderDlcNavSlots(activeKey) {
  if (typeof activeKey === "string" && activeKey) _lastSidebarActiveKey = activeKey;
  const curPath = (typeof location !== "undefined" ? location.pathname : "") || "";
  const pages = Array.isArray(STUDIO_PACK_CAPS.dlcPages) ? STUDIO_PACK_CAPS.dlcPages : [];
  const allPacks = Array.isArray(STUDIO_PACK_CAPS.allPacks) ? STUDIO_PACK_CAPS.allPacks : [];

  // 1) Full sidebar mount (index / gallery / assets / DLC pages)
  const sbSlot = document.getElementById("sidebarDlcSlot");
  if (sbSlot) {
    let html = `<div class="nav-section-sep"></div><div class="nav-section-label" style="padding-top:4px;">环境与扩展</div>`;
    html += `
      <button type="button" class="nav-item" onclick="openSetupCenterModal()" title="零基础环境体检、缺失检查与模型/节点一键下载" style="width:100%;text-align:left;cursor:pointer;">
        <span class="nav-ico">🩺</span>
        <span class="nav-lbl">环境体检与下载</span>
        <span class="nav-badge" id="sidebarSetupBadge" style="background:rgba(56,189,248,0.18);color:#7dd3fc;border:1px solid rgba(56,189,248,0.34);">一键</span>
      </button>`;
    pages.forEach(pg => {
      const isAct = (_lastSidebarActiveKey === pg.id) || (curPath === pg.url);
      const ico = STUDIO_NAV_SVGS[pg.icon] || STUDIO_NAV_SVGS.dlc;
      html += `
        <a class="nav-item ${isAct ? "active" : ""}" href="${escapeHtml(pg.url)}">
          <span class="nav-ico">${ico}</span>
          <span class="nav-lbl">${escapeHtml(pg.label)}</span>
          <span class="nav-badge" style="background:rgba(167,139,250,0.20);color:#d8b4fe;border:1px solid rgba(167,139,250,0.32);">${escapeHtml(pg.badge || "DLC")}</span>
        </a>`;
    });
    html += `
      <button type="button" class="nav-item" onclick="openDlcManagerModal()" title="扩展包管理、社区市场与 DIY 导出投稿" style="width:100%;text-align:left;cursor:pointer;">
        <span class="nav-ico">${STUDIO_NAV_SVGS.dlc}</span>
        <span class="nav-lbl">扩展与 DLC</span>
        <span class="nav-badge">${allPacks.length}</span>
      </button>`;
    sbSlot.innerHTML = html;
  }

  // 2) Slim Icon Rail (workbench / composer)
  const rail = document.querySelector(".wb2-rail");
  if (rail) {
    rail.querySelectorAll("[data-dlc-nav]").forEach(el => el.remove());
    const bottom = rail.querySelector(".wb2-rail-bottom");
    if (pages.length) {
      const sep = document.createElement("div");
      sep.className = "wb2-rail-sep";
      sep.setAttribute("data-dlc-nav", "1");
      sep.innerHTML = `<span class="wb2-rail-sec-lbl">可选 DLC</span>`;
      if (bottom) rail.insertBefore(sep, bottom); else rail.appendChild(sep);

      pages.forEach(pg => {
        const a = document.createElement("a");
        const isAct = curPath === pg.url;
        a.className = "wb2-rail-item" + (isAct ? " active" : "");
        a.href = pg.url;
        a.setAttribute("aria-label", pg.label);
        a.setAttribute("data-dlc-nav", "1");
        const ico = STUDIO_NAV_SVGS[pg.icon] || STUDIO_NAV_SVGS.dlc;
        a.innerHTML = `
          <span class="wb2-rail-ico">${ico}</span>
          <span class="wb2-rail-lbl">${escapeHtml(pg.label)}</span>
          <span class="wb2-rail-badge" style="background:rgba(167,139,250,0.22);color:#d8b4fe;">${escapeHtml(pg.badge || "DLC")}</span>`;
        if (bottom) rail.insertBefore(a, bottom); else rail.appendChild(a);
      });
    }
    if (bottom) {
      const setupBtn = document.createElement("button");
      setupBtn.type = "button";
      setupBtn.className = "wb2-rail-item";
      setupBtn.setAttribute("data-dlc-nav", "1");
      setupBtn.setAttribute("aria-label", "零基础环境体检与一键下载");
      setupBtn.onclick = () => openSetupCenterModal();
      setupBtn.innerHTML = `
        <span class="wb2-rail-ico">🩺</span>
        <span class="wb2-rail-lbl">环境体检与下载</span>
        <span class="wb2-rail-badge" style="background:rgba(56,189,248,0.18);color:#7dd3fc;">一键</span>`;
      bottom.insertBefore(setupBtn, bottom.firstChild);

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "wb2-rail-item";
      btn.setAttribute("data-dlc-nav", "1");
      btn.setAttribute("aria-label", "管理扩展包、社区市场与 DIY 导出");
      btn.onclick = () => openDlcManagerModal();
      btn.innerHTML = `
        <span class="wb2-rail-ico">${STUDIO_NAV_SVGS.dlc}</span>
        <span class="wb2-rail-lbl">扩展与 DLC</span>
        <span class="wb2-rail-badge">${allPacks.length}</span>`;
      bottom.insertBefore(btn, setupBtn.nextSibling);
    }
  }
}

/* ── Zero-Foundation Environment Diagnostics & 1-Click Installer Center ── */
let _SETUP_POLL_TIMER = null;
let _SETUP_USE_MIRROR = true;
let _SETUP_LAST_DIAG = null;
let _SETUP_API_CREATING = false;
let _SETUP_API_DELETE_ARM = "";
let _SETUP_API_EFFORT_DRAFT = "";

function _startSetupPoll() {
  if (_SETUP_POLL_TIMER) return;
  _SETUP_POLL_TIMER = setInterval(async () => {
    const running = await refreshSetupCenterModal();
    if (!running) {
      clearInterval(_SETUP_POLL_TIMER);
      _SETUP_POLL_TIMER = null;
      if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
    }
  }, 1200);
}

function closeSetupCenterModal() {
  const m = document.getElementById("studioSetupCenterModal");
  if (m) m.style.display = "none";
  if (_SETUP_POLL_TIMER) {
    clearInterval(_SETUP_POLL_TIMER);
    _SETUP_POLL_TIMER = null;
  }
}

async function openSetupCenterModal() {
  let overlay = document.getElementById("studioSetupCenterModal");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "studioSetupCenterModal";
    overlay.style.cssText = "position:fixed;inset:0;z-index:9999;background:rgba(4,7,14,0.78);backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:18px;";
    overlay.onclick = (e) => { if (e.target === overlay) closeSetupCenterModal(); };
    overlay.innerHTML = `
      <div style="width:min(760px,96vw);max-height:88vh;overflow:auto;background:#111624;border:1px solid rgba(255,255,255,0.13);border-radius:16px;padding:20px 22px;color:#e6edf7;box-shadow:0 24px 64px rgba(0,0,0,0.62);font-family:inherit;">
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:12px;flex-wrap:wrap;">
          <div>
            <div style="font-size:17px;font-weight:700;letter-spacing:0.2px;">🩺 零基础环境体检与一键安装中心</div>
            <div style="font-size:12px;color:#93a4be;margin-top:3px;">自动检查 ComfyUI、核心底模、2K 修脸、反推、锁姿与扩展节点缺失项；所有模型支持断点续传与国内镜像加速。</div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;">
            <label style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:#bae6fd;background:rgba(56,189,248,0.12);border:1px solid rgba(56,189,248,0.3);padding:5px 9px;border-radius:8px;cursor:pointer;white-space:nowrap;">
              <input type="checkbox" id="setupMirrorChk" checked onchange="_SETUP_USE_MIRROR=this.checked" />
              <span>⚡ 国内镜像 (hf-mirror)</span>
            </label>
            <button type="button" onclick="refreshSetupCenterModal(true)" style="padding:6px 11px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(255,255,255,0.07);border:1px solid rgba(255,255,255,0.14);color:#e2e8f0;">🔍 检查缺失项</button>
            <button type="button" onclick="closeSetupCenterModal()" style="background:rgba(255,255,255,0.07);color:#cbd5e1;border:1px solid rgba(255,255,255,0.12);border-radius:8px;width:32px;height:32px;cursor:pointer;font-size:15px;">✕</button>
          </div>
        </div>
        <div id="setupDlBar" style="display:none;margin-bottom:12px;padding:10px 13px;border-radius:11px;background:rgba(30,41,59,0.75);border:1px solid rgba(96,165,250,0.34);">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px;">
            <span id="setupDlText" style="font-size:12px;color:#dbeafe;word-break:break-word;">准备中...</span>
            <div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
              <span id="setupDlPct" style="font-size:12px;font-weight:700;color:#93c5fd;">0%</span>
              <button type="button" id="setupDlCancelBtn" onclick="_cancelSetupDownload()" style="display:none;padding:3px 9px;border-radius:7px;font-size:11px;font-weight:600;cursor:pointer;background:rgba(244,63,94,0.18);border:1px solid rgba(244,63,94,0.42);color:#fecdd3;">⏹ 暂停取消</button>
            </div>
          </div>
          <div style="height:6px;border-radius:999px;background:rgba(255,255,255,0.09);overflow:hidden;">
            <div id="setupDlFill" style="height:100%;width:0%;background:linear-gradient(90deg,#38bdf8,#818cf8);transition:width 0.25s ease;"></div>
          </div>
        </div>
        <div id="setupCenterBody" style="display:flex;flex-direction:column;gap:12px;">正在体检本机环境...</div>
      </div>`;
    document.body.appendChild(overlay);
  }
  overlay.style.display = "flex";
  const mChk = document.getElementById("setupMirrorChk");
  if (mChk) mChk.checked = _SETUP_USE_MIRROR;
  await refreshSetupCenterModal(true);
}

async function refreshSetupCenterModal(showToastOnScan) {
  const body = document.getElementById("setupCenterBody");
  const dlBar = document.getElementById("setupDlBar");
  if (!body) return false;
  try {
    const d = await fetch("/api/setup/diagnostics", { cache: "no-store" }).then(r => r.json());
    _SETUP_LAST_DIAG = d;
    const dl = d.download || {};
    if (dlBar) {
      if (dl.running || dl.error || dl.done || dl.cancelled) {
        dlBar.style.display = "block";
        const tEl = document.getElementById("setupDlText");
        const pEl = document.getElementById("setupDlPct");
        const fEl = document.getElementById("setupDlFill");
        const cBtn = document.getElementById("setupDlCancelBtn");
        if (tEl) {
          tEl.textContent = dl.error || dl.detail || "下载中...";
          tEl.style.color = dl.error ? "#fda4af" : (dl.done ? "#6ee7b7" : (dl.cancelled ? "#fde68a" : "#dbeafe"));
        }
        if (pEl) pEl.textContent = (dl.progress || 0) + "%";
        if (fEl) fEl.style.width = (dl.progress || 0) + "%";
        if (cBtn) cBtn.style.display = dl.running ? "inline-flex" : "none";
      } else {
        dlBar.style.display = "none";
      }
    }

    const sum = d.summary || {};
    const models = Array.isArray(d.models) ? d.models : [];
    const reqModels = models.filter(m => m.tier === "required");
    const recModels = models.filter(m => m.tier === "recommended");
    const missingRecIds = recModels.filter(m => !m.installed).map(m => m.id);
    const nodes = Array.isArray(d.nodes) ? d.nodes : [];

    const pill = (ok, txt, warn) => {
      const bg = ok ? "rgba(16,185,129,0.18)" : (warn ? "rgba(250,204,21,0.16)" : "rgba(244,63,94,0.18)");
      const bd = ok ? "rgba(52,211,153,0.40)" : (warn ? "rgba(250,204,21,0.40)" : "rgba(251,113,133,0.42)");
      const cl = ok ? "#6ee7b7" : (warn ? "#fde68a" : "#fda4af");
      return `<span style="font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:${bg};border:1px solid ${bd};color:${cl};white-space:nowrap;">${escapeHtml(txt)}</span>`;
    };

    const summaryBanner = sum.ready_to_generate
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 13px;border-radius:11px;background:rgba(16,185,129,0.12);border:1px solid rgba(52,211,153,0.34);flex-wrap:wrap;">
           <span style="font-size:12.5px;font-weight:700;color:#6ee7b7;">✅ 核心环境已就绪，可以直接出图！（已装 ${d.checkpoints_count || 0} 个底模${sum.missing_recommended_count ? ` · 另有 ${sum.missing_recommended_count} 项推荐增强模型可一键补齐` : " · 推荐模型已全部就绪"}）</span>
           ${missingRecIds.length ? `<button type="button" ${dl.running ? "disabled" : ""} onclick='_triggerSetupDownload(${JSON.stringify(missingRecIds)})' style="padding:5px 12px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer;background:rgba(56,189,248,0.22);border:1px solid rgba(56,189,248,0.52);color:#e0f2fe;">🚀 一键补齐全部推荐缺失 (${missingRecIds.length})</button>` : ""}
         </div>`
      : `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 13px;border-radius:11px;background:rgba(244,63,94,0.13);border:1px solid rgba(251,113,133,0.38);flex-wrap:wrap;">
           <span style="font-size:12.5px;font-weight:700;color:#fecdd3;">⚠️ 尚有必装项未就绪：${!d.comfy_root_valid ? "未定位 ComfyUI 目录" : (!d.comfy_online ? `ComfyUI (${d.comfy_port || 8188}) 未启动` : "")}${!d.has_checkpoint ? " · 缺少二次元底模（下方任选 1 个一键下载即可出图）" : ""}</span>
         </div>`;

    const renderModelCard = (m) => {
      const btnText = m.resumable_mb > 0 ? `▶ 续传 (${m.resumable_mb} MB)` : "⚡ 一键下载";
      const actBtn = m.installed
        ? `<span style="font-size:11.5px;font-weight:700;color:#6ee7b7;padding:5px 10px;">✓ 已安装</span>`
        : `<button type="button" ${dl.running ? "disabled" : ""} onclick='_triggerSetupDownload([${JSON.stringify(m.id)}])' style="flex-shrink:0;padding:6px 12px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer;background:rgba(95,160,255,0.20);border:1px solid rgba(95,160,255,0.50);color:#dbeafe;">${btnText}</button>`;
      const ckptOptional = (m.category === "checkpoint" && !!d.has_checkpoint);
      const isMissingReq = !m.installed && m.tier === "required" && !ckptOptional;
      const statusBadge = m.installed
        ? pill(true, "已就绪")
        : (ckptOptional
            ? pill(false, "未安装（可选备选）", true)
            : pill(false, isMissingReq ? "缺失 · 必装其一" : "未安装（可选）", !isMissingReq));
      return `
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding:11px 13px;border-radius:10px;background:rgba(255,255,255,0.025);border:1px solid rgba(255,255,255,${m.installed ? "0.10" : "0.08"});">
          <div style="min-width:0;flex:1;">
            <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;">
              <strong style="font-size:13px;color:#f1f5f9;">${escapeHtml(m.name)}</strong>
              <span style="font-size:11px;color:#7f91ad;">${escapeHtml(m.size_label)}</span>
              ${statusBadge}
            </div>
            <div style="font-size:11.5px;color:#93a4c2;margin-top:4px;line-height:1.45;">${escapeHtml(m.note)}</div>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
            ${actBtn}
            <button type="button" onclick="_openSetupDir('${escapeHtml(m.dest_kind)}')" title="打开本地保存目录" style="padding:6px 8px;border-radius:8px;font-size:11.5px;cursor:pointer;background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.12);color:#cbd5e1;">📁</button>
          </div>
        </div>`;
    };

    const nodesHtml = nodes.map(n => {
      const badge = n.loaded_live
        ? pill(true, "✓ 已加载")
        : (n.needs_comfy_restart ? pill(false, "已下载 · 重启 ComfyUI 生效", true) : (n.installed ? pill(true, "✓ 目录已存在") : pill(false, "未安装（可选）", true)));
      const act = n.installed
        ? `<a href="${escapeHtml(n.repo_url)}" target="_blank" rel="noopener" style="font-size:11.5px;color:#93c5fd;text-decoration:none;">GitHub ↗</a>`
        : `<button type="button" ${dl.running || !d.git_available || !d.comfy_root_valid ? "disabled" : ""} onclick='_triggerSetupNodeInstall(${JSON.stringify(n.id)})' title="${!d.git_available ? "需要先安装 Git" : "自动克隆至 custom_nodes 并安装依赖"}" style="flex-shrink:0;padding:6px 12px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer;background:rgba(167,139,250,0.20);border:1px solid rgba(167,139,250,0.48);color:#ede9fe;">⬇️ 一键安装节点</button>`;
      return `
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding:11px 13px;border-radius:10px;background:rgba(255,255,255,0.025);border:1px solid rgba(255,255,255,0.08);">
          <div style="min-width:0;flex:1;">
            <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;">
              <strong style="font-size:13px;color:#f1f5f9;">${escapeHtml(n.name)}</strong>
              ${badge}
            </div>
            <div style="font-size:11.5px;color:#93a4c2;margin-top:4px;line-height:1.45;">${escapeHtml(n.note)}</div>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">${act}</div>
        </div>`;
    }).join("");

    const installedOllamaList = (d.ollama_models || []).map(x => String(x || "").trim()).filter(Boolean);
    const findOllamaInstalled = (mid) => {
      const low = String(mid || "").toLowerCase();
      return installedOllamaList.find(x => {
        const xl = x.toLowerCase();
        return xl === low || xl === low + ":latest";
      }) || "";
    };
    const curatedOllamaModels = (d.ollama_catalog || []).slice(0, 2).flatMap(t => t.models || []).slice(0, 6);
    const matchedInstalledSet = new Set();
    const ollamaQuickCards = curatedOllamaModels.map(m => {
      const matchedName = findOllamaInstalled(m.id);
      if (matchedName) matchedInstalledSet.add(matchedName.toLowerCase());
      const btn = matchedName
        ? `<div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
            <span style="font-size:11px;color:#6ee7b7;font-weight:700;">✓ 已装</span>
            <button type="button" ${dl.running || !d.ollama_online ? "disabled" : ""} onclick='_triggerSetupOllamaDelete(${JSON.stringify(matchedName)}, ${JSON.stringify(m.size || "")})' title="从本机 Ollama 卸载以释放硬盘空间" style="padding:3px 8px;border-radius:6px;font-size:11px;font-weight:600;cursor:pointer;background:rgba(244,63,94,0.12);border:1px solid rgba(244,63,94,0.34);color:#fda4af;">🗑️ 卸载</button>
          </div>`
        : (d.ollama_online
          ? `<button type="button" ${dl.running ? "disabled" : ""} onclick='_triggerSetupOllamaPull(${JSON.stringify(m.id)})' style="flex-shrink:0;padding:4px 9px;border-radius:7px;font-size:11.5px;font-weight:600;cursor:pointer;background:rgba(95,160,255,0.18);border:1px solid rgba(95,160,255,0.45);color:#dbeafe;">↓ 一键拉取</button>`
          : `<span style="font-size:11px;color:#64748b;flex-shrink:0;">需先启动 Ollama</span>`);
      return `
        <div style="padding:9px 11px;border-radius:9px;background:rgba(255,255,255,0.025);border:1px solid rgba(255,255,255,0.08);display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <div style="min-width:0;">
            <div style="font-size:12px;font-weight:700;color:#eef3ff;">${escapeHtml(m.id)} <span style="font-weight:400;color:#7f91ad;font-size:11px;">${escapeHtml(m.size)}</span></div>
            <div style="font-size:11px;color:#93a4c2;margin-top:2px;">${escapeHtml(m.note)}</div>
          </div>
          ${btn}
        </div>`;
    }).join("");
    const extraOllamaModels = installedOllamaList.filter(x => !matchedInstalledSet.has(x.toLowerCase()));
    const extraOllamaHtml = extraOllamaModels.length ? `
      <div style="margin-top:9px;padding-top:9px;border-top:1px dashed rgba(255,255,255,0.08);">
        <div style="font-size:11.5px;color:#93a4c2;margin-bottom:6px;">本机其他已装 Ollama 模型（${extraOllamaModels.length} 个）：</div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;">
          ${extraOllamaModels.map(name => `
            <span style="display:inline-flex;align-items:center;gap:6px;padding:4px 8px;border-radius:8px;background:rgba(255,255,255,0.035);border:1px solid rgba(255,255,255,0.09);font-size:11.5px;color:#e2e8f0;">
              <span>${escapeHtml(name)}</span>
              <button type="button" ${dl.running || !d.ollama_online ? "disabled" : ""} onclick='_triggerSetupOllamaDelete(${JSON.stringify(name)}, "")' title="卸载此本地模型" style="padding:1px 6px;border-radius:5px;font-size:10.5px;font-weight:600;cursor:pointer;background:rgba(244,63,94,0.14);border:1px solid rgba(244,63,94,0.34);color:#fda4af;">🗑️ 卸载</button>
            </span>`).join("")}
        </div>
      </div>` : "";
    const isCloudAi = d.ai_provider === "openai_compat";
    const setupEffMap = { auto: "自动", none: "关", low: "低", medium: "中", high: "高" };
    const setupProfiles = Array.isArray(d.ai_profiles) ? d.ai_profiles : [];
    const activeSetupProf = _SETUP_API_CREATING
      ? null
      : (setupProfiles.find(p => p.id === d.ai_active_profile_id) || setupProfiles[0] || null);
    const setupEffort = _SETUP_API_CREATING
      ? (_SETUP_API_EFFORT_DRAFT || "auto")
      : (d.ai_reasoning_effort || (activeSetupProf && activeSetupProf.reasoning_effort) || "auto");
    const setupModelOpts = (() => {
      const ids = new Set();
      if (activeSetupProf) {
        (activeSetupProf.fetched_models || []).forEach(id => ids.add(id));
        (activeSetupProf.recommended_models || []).forEach(m => { if (m && m.id) ids.add(m.id); });
      }
      return Array.from(ids).slice(0, 120).map(id => `<option value="${escapeHtml(id)}"></option>`).join("");
    })();
    const slotPillsHtml = setupProfiles.map(p => {
      const active = !_SETUP_API_CREATING && activeSetupProf && p.id === activeSetupProf.id;
      const dot = p.ready ? "● " : "";
      const star = p.builtin ? "" : " ★";
      return `<button type="button" onclick='_selectSetupApiProfile(${JSON.stringify(p.id)})' title="${escapeHtml(p.note || p.api_base || "")}" style="padding:3px 9px;border-radius:999px;font-size:11px;font-weight:${active ? "700" : "500"};cursor:pointer;background:${active ? "rgba(56,189,248,0.22)" : "rgba(255,255,255,0.06)"};border:1px solid ${active ? "rgba(56,189,248,0.55)" : "rgba(255,255,255,0.14)"};color:${active ? "#e0f2fe" : "#dbeafe"};">${escapeHtml(dot + p.name + star)}</button>`;
    }).join("") + `<button type="button" onclick="_startCreateSetupApiSlot()" style="padding:3px 9px;border-radius:999px;font-size:11px;font-weight:700;cursor:pointer;background:${_SETUP_API_CREATING ? "rgba(56,189,248,0.24)" : "rgba(16,185,129,0.14)"};border:1px solid ${_SETUP_API_CREATING ? "rgba(56,189,248,0.60)" : "rgba(52,211,153,0.40)"};color:${_SETUP_API_CREATING ? "#e0f2fe" : "#a7f3d0"};">+ 新建自定义槽位</button>`;
    const showNameInput = _SETUP_API_CREATING || (activeSetupProf && !activeSetupProf.builtin);
    const valName = _SETUP_API_CREATING ? `自定义中转 #${setupProfiles.filter(p => !p.builtin).length + 1}` : ((activeSetupProf && activeSetupProf.name) || "");
    const valBase = _SETUP_API_CREATING ? "" : ((activeSetupProf && activeSetupProf.api_base) || d.ai_api_base || "");
    const valModel = _SETUP_API_CREATING ? "" : ((activeSetupProf && activeSetupProf.model) || d.ai_api_model || "");
    const valVision = _SETUP_API_CREATING ? "" : ((activeSetupProf && activeSetupProf.vision_model) || d.ai_vision_model || "");
    const hasKeyNow = _SETUP_API_CREATING ? false : (activeSetupProf ? !!activeSetupProf.has_api_key : !!d.ai_has_api_key);
    const maskedKeyNow = _SETUP_API_CREATING ? "" : (activeSetupProf ? activeSetupProf.api_key_masked : (d.ai_api_key_masked || "••••"));

    const imgProfiles = Array.isArray(d.image_api_profiles) ? d.image_api_profiles : [];
    const activeImgProf = _SETUP_IMG_CREATING
      ? null
      : (imgProfiles.find(p => p.id === d.image_active_profile_id) || imgProfiles[0] || null);
    const imgSlotPillsHtml = imgProfiles.map(p => {
      const act = !_SETUP_IMG_CREATING && activeImgProf && p.id === activeImgProf.id;
      const dot = p.configured ? "● " : "";
      const star = p.builtin ? "" : " ★";
      return `<button type="button" onclick='_selectSetupImgProfile(${JSON.stringify(p.id)})' title="${escapeHtml(p.note || p.api_base || "")}" style="padding:3px 9px;border-radius:999px;font-size:11px;font-weight:${act ? "700" : "500"};cursor:pointer;background:${act ? "rgba(56,189,248,0.22)" : "rgba(255,255,255,0.06)"};border:1px solid ${act ? "rgba(56,189,248,0.55)" : "rgba(255,255,255,0.14)"};color:${act ? "#e0f2fe" : "#dbeafe"};">${escapeHtml(dot + p.name + star)}</button>`;
    }).join("") + `<button type="button" onclick="_startCreateSetupImgSlot()" style="padding:3px 9px;border-radius:999px;font-size:11px;font-weight:700;cursor:pointer;background:${_SETUP_IMG_CREATING ? "rgba(56,189,248,0.24)" : "rgba(16,185,129,0.14)"};border:1px solid ${_SETUP_IMG_CREATING ? "rgba(56,189,248,0.60)" : "rgba(52,211,153,0.40)"};color:${_SETUP_IMG_CREATING ? "#e0f2fe" : "#a7f3d0"};">+ 自定义云端生图</button>`;
    const showImgName = _SETUP_IMG_CREATING || (activeImgProf && !activeImgProf.builtin);
    const imgNameVal = _SETUP_IMG_CREATING ? `自定义生图 #${imgProfiles.filter(p => !p.builtin).length + 1}` : ((activeImgProf && activeImgProf.name) || "");
    const imgBaseVal = _SETUP_IMG_CREATING ? "" : ((activeImgProf && activeImgProf.api_base) || "");
    const imgModelVal = _SETUP_IMG_CREATING ? "" : ((activeImgProf && activeImgProf.model) || "");
    const imgProtoVal = _SETUP_IMG_CREATING ? "openai_images" : ((activeImgProf && activeImgProf.protocol) || "openai_images");
    const imgModelDatalist = (() => {
      const lst = (activeImgProf && Array.isArray(activeImgProf.recommended_models)) ? activeImgProf.recommended_models : [];
      return lst.map(m => `<option value="${escapeHtml(m)}"></option>`).join("");
    })();
    const desktopMetaNote = (d.comfy_data_root && d.comfy_data_root !== d.comfy_root)
      ? `<div style="margin-top:6px;font-size:11px;color:#93c5fd;">已识别数据目录：<code>${escapeHtml(d.comfy_data_root)}</code>${d.extra_model_dirs_count ? ` · 含 ${d.extra_model_dirs_count} 处模型路径（含 extra_model_paths.yaml）` : ""}</div>`
      : (d.extra_model_dirs_count ? `<div style="margin-top:6px;font-size:11px;color:#8fa1bd;">已挂载 ${d.extra_model_dirs_count} 处模型目录（含 extra_model_paths.yaml 自动扫描）</div>` : "");

    body.innerHTML = `
      ${summaryBanner}
      <div style="padding:12px 14px;border-radius:12px;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:13.5px;color:#f8fafc;">0. ComfyUI 本体与目录定位</strong>
            ${d.comfy_online ? pill(true, `🟢 服务在线 (${d.comfy_port || 8188}${d.comfy_install_type === "desktop" ? " · Desktop" : ""})`) : (d.comfy_launch_state === "starting" ? pill(false, "⏳ 正在后台启动 ComfyUI...", true) : (d.comfy_root_valid ? pill(false, "🟡 已定位目录 · 请启动 ComfyUI", true) : pill(false, "🔴 未找到 ComfyUI")))}
            ${d.desktop_detected ? pill(true, "💻 ComfyUI Desktop 兼容") : ""}
            ${(d.platform === "darwin" || d.is_mps) ? pill(true, "🍎 Apple Silicon MPS 自动适配") : ""}
          </div>
          <a href="https://www.comfy.org/download" target="_blank" rel="noopener" style="font-size:11.5px;color:#93c5fd;text-decoration:none;border-bottom:1px dashed rgba(147,197,253,0.4);">尚未安装？下载 ComfyUI Desktop 官方一键版 ↗</a>
        </div>
        <div style="display:flex;gap:7px;align-items:center;flex-wrap:wrap;">
          <input type="text" id="setupComfyRootInput" value="${escapeHtml(d.comfy_root || "")}" placeholder="本机 ComfyUI 根目录路径（支持官方 Desktop / 便携版）" style="flex:2;min-width:210px;padding:6px 10px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
          <input type="text" id="setupComfyUrlInput" value="${escapeHtml(d.comfy_url || "http://127.0.0.1:8188")}" placeholder="接口 URL（默认 :8188，Desktop 默认 :8000）" style="flex:1;min-width:170px;padding:6px 10px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
          <button type="button" onclick="_triggerSetupScanComfy(false)" style="padding:6px 11px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(56,189,248,0.18);border:1px solid rgba(56,189,248,0.44);color:#bae6fd;">🔍 自动扫描</button>
          <button type="button" onclick="_triggerSetupScanComfy(true)" style="padding:6px 11px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#e2e8f0;">保存路径/端口</button>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-top:8px;padding-top:8px;border-top:1px dashed rgba(255,255,255,0.08);">
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:11.5px;color:#cbd5e1;cursor:pointer;">
            <input type="checkbox" id="setupAutoStartComfyChk" ${d.auto_start_comfy !== false ? "checked" : ""} onchange="_toggleSetupAutoStartComfy(this.checked)" />
            <span>启动星映时自动后台拉起本机 ComfyUI（云端/远程模式自动跳过）</span>
          </label>
          ${(!d.comfy_online && d.comfy_can_launch) ? `<button type="button" id="setupLaunchComfyBtn" onclick="_triggerSetupLaunchComfy(this)" style="padding:4px 10px;border-radius:7px;font-size:11.5px;font-weight:600;cursor:pointer;background:rgba(16,185,129,0.18);border:1px solid rgba(52,211,153,0.45);color:#6ee7b7;">▶ 立即启动 ComfyUI</button>` : ""}
        </div>
        ${desktopMetaNote}
      </div>

      <div style="padding:12px 14px;border-radius:12px;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:13.5px;color:#f8fafc;">1. 核心二次元底模（必装至少 1 个即可出图）</strong>
            ${d.has_checkpoint ? pill(true, `✓ 本机已有 ${d.checkpoints_count} 个底模`) : pill(false, "🔴 缺少底模")}
          </div>
          <button type="button" onclick="_openSetupDir('checkpoints')" style="padding:4px 9px;border-radius:7px;font-size:11.5px;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.12);color:#cbd5e1;">📁 checkpoints 目录</button>
        </div>
        ${(Array.isArray(d.checkpoints) && d.checkpoints.length) ? `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:9px;padding:7px 10px;border-radius:8px;background:rgba(16,185,129,0.08);border:1px solid rgba(52,211,153,0.22);font-size:11.5px;color:#a7f3d0;"><span style="color:#6ee7b7;font-weight:700;">已识别本机底模：</span>${d.checkpoints.map(fn => `<code style="padding:1px 6px;border-radius:5px;background:rgba(15,23,42,0.72);border:1px solid rgba(52,211,153,0.28);color:#d1fae5;font-size:11px;">${escapeHtml(fn)}</code>`).join("")}</div>` : ""}
        <div style="display:flex;flex-direction:column;gap:8px;">${reqModels.map(renderModelCard).join("")}</div>
      </div>

      <div style="padding:12px 14px;border-radius:12px;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:13.5px;color:#f8fafc;">2. 推荐增强模型（解锁 2K 修脸 / 拖图反推 / 3D 锁姿）</strong>
            ${missingRecIds.length === 0 ? pill(true, "✓ 已全部就绪") : pill(false, `可补齐 ${missingRecIds.length} 项`, true)}
          </div>
          ${missingRecIds.length ? `<button type="button" ${dl.running ? "disabled" : ""} onclick='_triggerSetupDownload(${JSON.stringify(missingRecIds)})' style="padding:5px 11px;border-radius:8px;font-size:11.5px;font-weight:700;cursor:pointer;background:rgba(56,189,248,0.18);border:1px solid rgba(56,189,248,0.46);color:#e0f2fe;">🚀 一键下载缺失推荐项</button>` : ""}
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;">${recModels.map(renderModelCard).join("")}</div>
      </div>

      <div style="padding:12px 14px;border-radius:12px;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:13.5px;color:#f8fafc;">3. ComfyUI 可选扩展节点（一键安装至 custom_nodes）</strong>
            ${d.git_available ? pill(true, "Git 就绪") : pill(false, "未检测到 Git", true)}
          </div>
          <button type="button" onclick="_openSetupDir('custom_nodes')" style="padding:4px 9px;border-radius:7px;font-size:11.5px;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.12);color:#cbd5e1;">📁 custom_nodes</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;">${nodesHtml}</div>
      </div>

      <div style="padding:12px 14px;border-radius:12px;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:13.5px;color:#f8fafc;">4. AI 改词与视觉诊断（可选 · 推荐云端 API 或本地 Ollama）</strong>
            ${d.ai_ready ? pill(true, `✓ ${d.ai_label || "已就绪"}`) : pill(false, "未配置（不影响 0 秒直拼出图）", true)}
          </div>
          <div style="display:flex;align-items:center;gap:6px;">
            <button type="button" onclick="_switchSetupAiProvider('openai_compat')" style="padding:4px 9px;border-radius:7px;font-size:11.5px;font-weight:600;cursor:pointer;background:${d.ai_provider === "openai_compat" ? "rgba(56,189,248,0.25)" : "rgba(255,255,255,0.05)"};border:1px solid ${d.ai_provider === "openai_compat" ? "rgba(56,189,248,0.55)" : "rgba(255,255,255,0.12)"};color:#e0f2fe;">☁️ 云端 / 兼容 API</button>
            <button type="button" onclick="_switchSetupAiProvider('ollama')" style="padding:4px 9px;border-radius:7px;font-size:11.5px;font-weight:600;cursor:pointer;background:${d.ai_provider !== "openai_compat" ? "rgba(56,189,248,0.25)" : "rgba(255,255,255,0.05)"};border:1px solid ${d.ai_provider !== "openai_compat" ? "rgba(56,189,248,0.55)" : "rgba(255,255,255,0.12)"};color:#e0f2fe;">🖥️ 本地 Ollama</button>
          </div>
        </div>

        <div style="padding:10px 12px;border-radius:10px;background:rgba(15,23,42,0.55);border:1px solid rgba(96,165,250,0.22);display:${isCloudAi ? "block" : "none"};">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:7px;flex-wrap:wrap;">
            <span style="font-size:12px;font-weight:700;color:#bae6fd;">☁️ 方案 A（推荐 · 0 显存占用 · 8GB 显卡 / Mac 首选）：OpenAI 兼容 API（多槽位 + 推理强度）</span>
            <span style="font-size:11px;color:#7f91ad;">Key 仅存本机 studio_config.json</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px;">
            ${slotPillsHtml}
          </div>
          ${_SETUP_API_CREATING ? `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:7px;align-items:center;"><span style="font-size:11px;color:#93a4c2;">快速填模板：</span>${(d.ai_presets || []).map(p => `<button type="button" onclick='_applySetupApiPreset(${JSON.stringify(p.id)})' title="${escapeHtml(p.note || "")}" style="padding:2px 8px;border-radius:999px;font-size:10.5px;cursor:pointer;background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.12);color:#cbd5e1;">${escapeHtml(p.short_name || p.label)}</button>`).join("")}</div>` : ""}
          ${showNameInput ? `<div style="margin-bottom:7px;display:flex;gap:7px;align-items:center;"><input type="text" id="setupApiProfileName" value="${escapeHtml(valName)}" placeholder="自定义槽位名称（如：公司中转 / DeepSeek 备用）" style="flex:1;padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.14);color:#e6edf7;font-size:12px;" />${!_SETUP_API_CREATING && activeSetupProf && !activeSetupProf.builtin ? `<button type="button" onclick="_deleteSetupApiSlot()" style="padding:6px 10px;border-radius:8px;font-size:11.5px;font-weight:600;cursor:pointer;background:rgba(244,63,94,0.14);border:1px solid rgba(244,63,94,0.40);color:#fda4af;">${_SETUP_API_DELETE_ARM === activeSetupProf.id ? "确认删除?" : "🗑️ 删除此槽位"}</button>` : `<button type="button" onclick="_cancelCreateSetupApiSlot()" style="padding:6px 10px;border-radius:8px;font-size:11.5px;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#cbd5e1;">取消新建</button>`}</div>` : ""}
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:7px;">
            <input type="text" id="setupApiBase" value="${escapeHtml(valBase)}" placeholder="API Base URL（如 https://api.deepseek.com/v1）" style="padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            <input type="password" id="setupApiKey" autocomplete="off" placeholder="${hasKeyNow ? `已保存 (${escapeHtml(maskedKeyNow || "••••")})，留空不变` : "API Key（本地 LM Studio 可留空）"}" style="padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            <div style="display:flex;gap:5px;">
              <input type="text" id="setupApiModel" list="setupApiModelDatalist" value="${escapeHtml(valModel)}" placeholder="文本模型（选择或输入，如 gemini-2.5-flash）" style="flex:1;min-width:0;padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
              <button type="button" id="setupApiFetchBtn" onclick="_fetchSetupApiModels()" title="从上游 /models 接口拉取可用模型" style="padding:0 10px;border-radius:8px;font-size:11.5px;font-weight:600;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#bae6fd;flex-shrink:0;">↻ 拉取</button>
            </div>
            <input type="text" id="setupApiVisionModel" list="setupApiModelDatalist" value="${escapeHtml(valVision)}" placeholder="视觉模型（可选，留空默认同文本模型）" style="padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            <datalist id="setupApiModelDatalist">${setupModelOpts}</datalist>
          </div>
          <div style="display:flex;align-items:center;gap:6px;margin-top:8px;flex-wrap:wrap;">
            <span style="font-size:11.5px;color:#93a4c2;">推理强度：</span>
            ${Object.entries(setupEffMap).map(([k, lbl]) => {
              const on = setupEffort === k;
              return `<button type="button" onclick='_setSetupApiEffort(${JSON.stringify(k)})' style="padding:3px 9px;border-radius:7px;font-size:11px;font-weight:600;cursor:pointer;background:${on ? "rgba(56,189,248,0.22)" : "rgba(255,255,255,0.05)"};border:1px solid ${on ? "rgba(56,189,248,0.52)" : "rgba(255,255,255,0.12)"};color:${on ? "#e0f2fe" : "#cbd5e1"};">${escapeHtml(lbl)}</button>`;
            }).join("")}
          </div>
          <div style="display:flex;align-items:center;gap:8px;margin-top:8px;flex-wrap:wrap;">
            <button type="button" onclick="_saveSetupApiConfig()" style="padding:6px 13px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer;background:rgba(56,189,248,0.22);border:1px solid rgba(56,189,248,0.52);color:#e0f2fe;">${_SETUP_API_CREATING ? "💾 创建并启用" : "💾 保存槽位"}</button>
            <button type="button" id="setupApiTestBtn" onclick="_testSetupApiConfig()" style="padding:6px 12px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#e2e8f0;">⚡ 测试连通</button>
            <span id="setupApiTestMsg" style="font-size:11.5px;color:#93a4c2;"></span>
          </div>
        </div>

        <div style="padding:10px 12px;border-radius:10px;background:rgba(15,23,42,0.42);border:1px solid rgba(148,163,184,0.16);display:${isCloudAi ? "none" : "block"};">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:7px;flex-wrap:wrap;">
            <span style="font-size:12px;font-weight:700;color:#cbd5e1;">🖥️ 方案 B（完全离线 / 无审查本地跑）：本机 Ollama ${d.ollama_online ? `(在线 · ${installedOllamaList.length} 模型)` : "(未启动)"}</span>
            ${!d.ollama_online ? `<a href="https://ollama.com/download" target="_blank" rel="noopener" style="font-size:11.5px;color:#93c5fd;text-decoration:none;">下载 Ollama ↗</a>` : `<span style="font-size:11px;color:#7f91ad;">支持一键拉取或卸载清理硬盘</span>`}
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:8px;">${ollamaQuickCards}</div>
          ${extraOllamaHtml}
        </div>
      </div>

      <div style="padding:12px 14px;border-radius:12px;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:9px;flex-wrap:wrap;">
          <strong style="font-size:13.5px;color:#f8fafc;">5. 外部 Agent 桥接（DeepSeek Harness）与云端生图 API</strong>
          ${pill(true, d.image_engine === "cloud_api" ? "当前工作台：☁️ 云端生图" : "当前工作台：🖥️ 本地 ComfyUI")}
        </div>
        <div style="padding:9px 11px;border-radius:10px;background:rgba(15,23,42,0.48);border:1px solid rgba(148,163,184,0.18);margin-bottom:9px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
            <span style="font-size:12px;font-weight:700;color:#e2e8f0;">🔌 对外提供 OpenAI Images 兼容接口（供 DeepSeek Harness / 外部客户端直调本机 5070）</span>
            <button type="button" onclick="copyTextSafe('${escapeHtml(d.image_bridge_url || "http://127.0.0.1:8199/v1")}','已复制桥接地址')" style="padding:3px 9px;border-radius:7px;font-size:11px;font-weight:600;cursor:pointer;background:rgba(95,160,255,0.18);border:1px solid rgba(95,160,255,0.45);color:#dbeafe;">📋 复制 /v1 地址</button>
          </div>
          <div style="font-size:11.5px;color:#93a4c2;margin-top:5px;line-height:1.5;">
            地址：<code>${escapeHtml(d.image_bridge_url || "http://127.0.0.1:8199/v1")}</code> · 可用模型：<code>xingying-draft</code> / <code>xingying-high</code> / <code>xingying-2k</code><br/>
            在 DeepSeek Harness「设置 → 生图模型 → 切换为自定义 API」填入上述地址即可（API Key 可任意填）。
          </div>
        </div>
        <div style="padding:9px 11px;border-radius:10px;background:rgba(15,23,42,0.55);border:1px solid rgba(96,165,250,0.22);">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:7px;flex-wrap:wrap;">
            <span style="font-size:12px;font-weight:700;color:#bae6fd;">☁️ 工作台云端生图槽位（魔搭 ModelScope / 硅基流动 / OpenAI · 免显卡直接出图入库）</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px;">${imgSlotPillsHtml}</div>
          ${showImgName ? `<div style="margin-bottom:7px;display:flex;gap:7px;align-items:center;"><input type="text" id="setupImgProfileName" value="${escapeHtml(imgNameVal)}" placeholder="自定义生图槽位名称" style="flex:1;padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.14);color:#e6edf7;font-size:12px;" />${!_SETUP_IMG_CREATING && activeImgProf && !activeImgProf.builtin ? `<button type="button" onclick="_deleteSetupImgSlot()" style="padding:6px 10px;border-radius:8px;font-size:11.5px;font-weight:600;cursor:pointer;background:rgba(244,63,94,0.14);border:1px solid rgba(244,63,94,0.40);color:#fda4af;">🗑️ 删除槽位</button>` : `<button type="button" onclick="_SETUP_IMG_CREATING=false;refreshSetupCenterModal(false)" style="padding:6px 10px;border-radius:8px;font-size:11.5px;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#cbd5e1;">取消新建</button>`}</div>` : ""}
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:7px;">
            <input type="text" id="setupImgBase" value="${escapeHtml(imgBaseVal)}" placeholder="API 地址（如 https://api-inference.modelscope.cn/v1）" style="padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            <input type="password" id="setupImgKey" autocomplete="off" placeholder="${activeImgProf && activeImgProf.has_api_key ? `已保存 (${escapeHtml(activeImgProf.api_key_masked || "••••")})，留空不变` : "API Key / ModelScope Token"}" style="padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            <input type="text" id="setupImgModel" list="setupImgModelDatalist" value="${escapeHtml(imgModelVal)}" placeholder="模型 ID（如 Qwen/Qwen-Image-2.1-Turbo）" style="padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            <datalist id="setupImgModelDatalist">${imgModelDatalist}</datalist>
            <select id="setupImgProto" style="padding:6px 9px;border-radius:8px;background:#0b0f19;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;">
              <option value="modelscope_async" ${imgProtoVal === "modelscope_async" ? "selected" : ""}>魔搭异步协议 (ModelScope Async)</option>
              <option value="openai_images" ${imgProtoVal !== "modelscope_async" ? "selected" : ""}>标准 OpenAI Images (/images/generations)</option>
            </select>
          </div>
          <div style="display:flex;align-items:center;gap:8px;margin-top:8px;flex-wrap:wrap;">
            <button type="button" onclick="_saveSetupImgConfig()" style="padding:6px 13px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer;background:rgba(56,189,248,0.22);border:1px solid rgba(56,189,248,0.52);color:#e0f2fe;">${_SETUP_IMG_CREATING ? "💾 创建生图槽位" : "💾 保存生图配置"}</button>
            <span style="font-size:11px;color:#8fa1bd;">可在工作台左侧「画幅与渲染」随时切换本地/云端出图。</span>
          </div>
        </div>
      </div>
    `;

    if (showToastOnScan && typeof showToast === "function") {
      showToast(sum.ready_to_generate ? "环境体检完成：核心已就绪！" : "环境体检完成：已标出缺失项，可一键下载补齐");
    }
    if (dl.running) _startSetupPoll();
    return !!dl.running;
  } catch (e) {
    body.innerHTML = `<div style="color:#fda4af;padding:12px;font-size:12.5px;">环境体检失败：${escapeHtml(e.message || e)}</div>`;
    return false;
  }
}

async function _triggerSetupDownload(itemIds) {
  try {
    const res = await fetch("/api/setup/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ item_ids: itemIds, mirror: !!_SETUP_USE_MIRROR }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "启动下载失败");
    if (typeof showToast === "function") showToast("已开始后台下载（支持断点续传）");
    await refreshSetupCenterModal(false);
    _startSetupPoll();
  } catch (e) {
    if (typeof showToast === "function") showToast("下载启动失败：" + (e.message || e));
  }
}

async function _cancelSetupDownload() {
  try {
    await fetch("/api/setup/cancel", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (typeof showToast === "function") showToast("已中止下载并保留断点");
    await refreshSetupCenterModal(false);
  } catch {}
}

async function _triggerSetupScanComfy(useInput) {
  const customRoot = useInput ? (document.getElementById("setupComfyRootInput")?.value || "").trim() : "";
  const customUrl = useInput ? (document.getElementById("setupComfyUrlInput")?.value || "").trim() : "";
  try {
    const res = await fetch("/api/setup/scan_comfy", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ custom_root: customRoot, custom_url: customUrl }),
    });
    const d = await res.json();
    if (!d.ok) {
      if (typeof showToast === "function") showToast(d.error || "未找到 ComfyUI 目录");
    } else if (typeof showToast === "function") {
      showToast(`已定位并保存 ComfyUI：${d.comfy_root}${d.comfy_url ? " · " + d.comfy_url : ""}`);
    }
    await refreshSetupCenterModal(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("扫描失败：" + (e.message || e));
  }
}

async function _toggleSetupAutoStartComfy(enabled) {
  try {
    const res = await fetch("/api/comfy/autostart_config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ auto_start_comfy: !!enabled }),
    });
    const d = await res.json();
    if (typeof showToast === "function") showToast(d.auto_start_comfy ? "已开启启动星映时自动拉起 ComfyUI" : "已关闭自动拉起 ComfyUI");
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false, true);
  } catch (e) {
    if (typeof showToast === "function") showToast("保存失败：" + (e.message || e));
  }
}

async function _triggerSetupLaunchComfy(btn) {
  if (btn) { btn.disabled = true; btn.textContent = "⏳ 启动中..."; }
  try {
    const res = await fetch("/api/comfy/launch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    const d = await res.json();
    if (d.message && typeof showToast === "function") showToast(d.message);
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false, true);
  } catch (e) {
    if (typeof showToast === "function") showToast("启动失败：" + (e.message || e));
    if (btn) { btn.disabled = false; btn.textContent = "▶ 立即启动 ComfyUI"; }
  }
}

let _SETUP_IMG_CREATING = false;

async function _selectSetupImgProfile(pid) {
  _SETUP_IMG_CREATING = false;
  await fetch("/api/image_api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "switch_profile", profile_id: pid }),
  }).catch(() => {});
  await refreshSetupCenterModal(false);
}

function _startCreateSetupImgSlot() {
  _SETUP_IMG_CREATING = true;
  refreshSetupCenterModal(false);
}

async function _deleteSetupImgSlot() {
  const prof = (_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.image_api_profiles || []).find(p => p.id === _SETUP_LAST_DIAG.image_active_profile_id);
  if (!prof || prof.builtin) return;
  try {
    const res = await fetch("/api/image_api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "delete_profile", profile_id: prof.id }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "删除失败");
    if (typeof showToast === "function") showToast("已删除生图槽位：" + prof.name);
    await refreshSetupCenterModal(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("删除失败：" + (e.message || e));
  }
}

async function _saveSetupImgConfig() {
  const nameVal = (document.getElementById("setupImgProfileName")?.value || "").trim();
  const base = (document.getElementById("setupImgBase")?.value || "").trim();
  const key = (document.getElementById("setupImgKey")?.value || "").trim();
  const model = (document.getElementById("setupImgModel")?.value || "").trim();
  const proto = (document.getElementById("setupImgProto")?.value || "openai_images").trim();
  try {
    const body = _SETUP_IMG_CREATING
      ? { action: "create_profile", profile_name: nameVal || "自定义生图", api_base: base, api_key: key, model, protocol: proto }
      : {
          action: "update_profile",
          profile_id: _SETUP_LAST_DIAG ? _SETUP_LAST_DIAG.image_active_profile_id : "modelscope",
          ...(nameVal ? { profile_name: nameVal } : {}),
          api_base: base,
          ...(key ? { api_key: key } : {}),
          model,
          protocol: proto,
        };
    const res = await fetch("/api/image_api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "保存失败");
    _SETUP_IMG_CREATING = false;
    if (typeof showToast === "function") showToast("云端生图配置已保存");
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("保存失败：" + (e.message || e));
  }
}

function _applySetupApiPreset(presetId) {
  const p = ((_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.ai_presets) || []).find(x => x.id === presetId);
  if (!p) return;
  const bEl = document.getElementById("setupApiBase");
  const mEl = document.getElementById("setupApiModel");
  const vEl = document.getElementById("setupApiVisionModel");
  const msgEl = document.getElementById("setupApiTestMsg");
  if (bEl) bEl.value = p.api_base || "";
  if (mEl) mEl.value = p.text_model || "";
  if (vEl) vEl.value = p.vision_model || "";
  if (msgEl) { msgEl.style.color = "#93c5fd"; msgEl.textContent = p.note || ""; }
}

async function _selectSetupApiProfile(profileId) {
  _SETUP_API_CREATING = false;
  _SETUP_API_DELETE_ARM = "";
  try {
    const res = await fetch("/api/ai/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "switch_profile", profile_id: profileId, ai_provider: "openai_compat" }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "切换槽位失败");
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("切换失败：" + (e.message || e));
  }
}

async function _startCreateSetupApiSlot() {
  _SETUP_API_CREATING = true;
  _SETUP_API_DELETE_ARM = "";
  _SETUP_API_EFFORT_DRAFT = "auto";
  await refreshSetupCenterModal(false);
  const nEl = document.getElementById("setupApiProfileName");
  if (nEl) setTimeout(() => { nEl.focus(); nEl.select(); }, 20);
}

async function _cancelCreateSetupApiSlot() {
  _SETUP_API_CREATING = false;
  _SETUP_API_DELETE_ARM = "";
  await refreshSetupCenterModal(false);
}

async function _deleteSetupApiSlot() {
  const profs = (_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.ai_profiles) || [];
  const active = profs.find(p => p.id === _SETUP_LAST_DIAG.ai_active_profile_id);
  if (!active || active.builtin) return;
  if (_SETUP_API_DELETE_ARM !== active.id) {
    _SETUP_API_DELETE_ARM = active.id;
    await refreshSetupCenterModal(false);
    return;
  }
  _SETUP_API_DELETE_ARM = "";
  try {
    const res = await fetch("/api/ai/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "delete_profile", profile_id: active.id }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "删除失败");
    if (typeof showToast === "function") showToast("已删除槽位：" + active.name);
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("删除失败：" + (e.message || e));
  }
}

async function _setSetupApiEffort(eff) {
  if (_SETUP_API_CREATING) {
    _SETUP_API_EFFORT_DRAFT = eff;
    await refreshSetupCenterModal(false);
    return;
  }
  try {
    const res = await fetch("/api/ai/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        action: "update_profile",
        profile_id: (_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.ai_active_profile_id) || "",
        ai_reasoning_effort: eff,
      }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "设置失败");
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("设置推理强度失败：" + (e.message || e));
  }
}

async function _fetchSetupApiModels() {
  const btn = document.getElementById("setupApiFetchBtn");
  const msgEl = document.getElementById("setupApiTestMsg");
  const base = (document.getElementById("setupApiBase")?.value || "").trim();
  const key = (document.getElementById("setupApiKey")?.value || "").trim();
  if (btn) btn.disabled = true;
  if (msgEl) { msgEl.style.color = "#93c5fd"; msgEl.textContent = "正在拉取 /models ..."; }
  try {
    const body = {
      profile_id: _SETUP_API_CREATING ? "__new__" : ((_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.ai_active_profile_id) || ""),
      ai_api_base: base,
      save: !_SETUP_API_CREATING,
    };
    if (key) body.ai_api_key = key;
    const res = await fetch("/api/ai/models", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || "拉取失败");
    const dl = document.getElementById("setupApiModelDatalist");
    if (dl && Array.isArray(d.models)) {
      dl.innerHTML = d.models.slice(0, 120).map(m => `<option value="${escapeHtml(m.id)}"></option>`).join("");
    }
    if (msgEl) { msgEl.style.color = "#6ee7b7"; msgEl.textContent = `✅ 已拉取 ${d.count} 个模型，可在文本/视觉框下拉选择`; }
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (msgEl) { msgEl.style.color = "#fda4af"; msgEl.textContent = "⚠️ " + (e.message || e); }
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function _switchSetupAiProvider(prov) {
  try {
    const res = await fetch("/api/ai/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ai_provider: prov }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "切换失败");
    if (typeof showToast === "function") showToast(prov === "openai_compat" ? "已切换为云端 / 兼容 API 模式" : "已切换为本地 Ollama 模式");
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("切换失败：" + (e.message || e));
  }
}

async function _saveSetupApiConfig() {
  const nameVal = (document.getElementById("setupApiProfileName")?.value || "").trim();
  const base = (document.getElementById("setupApiBase")?.value || "").trim();
  const key = (document.getElementById("setupApiKey")?.value || "").trim();
  const model = (document.getElementById("setupApiModel")?.value || "").trim();
  const vModel = (document.getElementById("setupApiVisionModel")?.value || "").trim();
  const msgEl = document.getElementById("setupApiTestMsg");
  if (!base || !model) {
    if (msgEl) { msgEl.style.color = "#fda4af"; msgEl.textContent = "请至少填写 Base URL 和文本模型名。"; }
    return;
  }
  try {
    const body = {
      action: _SETUP_API_CREATING ? "create_profile" : "update_profile",
      ai_provider: "openai_compat",
      ai_api_base: base,
      ai_api_model: model,
      ai_vision_model: vModel,
    };
    if (_SETUP_API_CREATING) {
      if (nameVal) body.profile_name = nameVal;
      body.ai_reasoning_effort = _SETUP_API_EFFORT_DRAFT || "auto";
    } else if (_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.ai_active_profile_id) {
      body.profile_id = _SETUP_LAST_DIAG.ai_active_profile_id;
      if (nameVal) body.profile_name = nameVal;
    }
    if (key) body.ai_api_key = key;
    const res = await fetch("/api/ai/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "保存失败");
    _SETUP_API_CREATING = false;
    _SETUP_API_DELETE_ARM = "";
    if (typeof showToast === "function") showToast(`已保存并启用 ${d.ai_active_profile_name || ""} · ${model}`);
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (msgEl) { msgEl.style.color = "#fda4af"; msgEl.textContent = "保存失败：" + (e.message || e); }
  }
}

async function _testSetupApiConfig() {
  const btn = document.getElementById("setupApiTestBtn");
  const msgEl = document.getElementById("setupApiTestMsg");
  const base = (document.getElementById("setupApiBase")?.value || "").trim();
  const key = (document.getElementById("setupApiKey")?.value || "").trim();
  const model = (document.getElementById("setupApiModel")?.value || "").trim();
  if (btn) btn.disabled = true;
  if (msgEl) { msgEl.style.color = "#93c5fd"; msgEl.textContent = "正在测试连通性与推理参数..."; }
  try {
    const res = await fetch("/api/ai/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        profile_id: _SETUP_API_CREATING ? "__new__" : ((_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.ai_active_profile_id) || ""),
        ai_api_base: base,
        ai_api_key: key,
        ai_api_model: model,
        ai_reasoning_effort: _SETUP_API_CREATING ? (_SETUP_API_EFFORT_DRAFT || "auto") : ((_SETUP_LAST_DIAG && _SETUP_LAST_DIAG.ai_reasoning_effort) || "auto"),
      }),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || "连接失败");
    const effNote = d.reasoning_fallback ? " · 推理参数已自动兼容降级" : "";
    if (msgEl) { msgEl.style.color = "#6ee7b7"; msgEl.textContent = `✅ 连通成功 (${d.latency_ms}ms) · ${d.model}${effNote}`; }
  } catch (e) {
    if (msgEl) { msgEl.style.color = "#fda4af"; msgEl.textContent = "❌ " + (e.message || e); }
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function _triggerSetupNodeInstall(nodeId) {
  try {
    const res = await fetch("/api/setup/install_node", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ node_id: nodeId }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "节点安装启动失败");
    if (typeof showToast === "function") showToast("开始安装 ComfyUI 节点...");
    await refreshSetupCenterModal(false);
    _startSetupPoll();
  } catch (e) {
    if (typeof showToast === "function") showToast("安装失败：" + (e.message || e));
  }
}

async function _triggerSetupOllamaPull(modelId) {
  try {
    const res = await fetch("/api/models/pull_ollama", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: modelId }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "拉取失败");
    if (typeof showToast === "function") showToast("开始拉取 Ollama 模型：" + modelId);
    await refreshSetupCenterModal(false);
    _startSetupPoll();
  } catch (e) {
    if (typeof showToast === "function") showToast("拉取失败：" + (e.message || e));
  }
}

async function _triggerSetupOllamaDelete(modelId, sizeHint) {
  const sz = sizeHint ? `（约 ${sizeHint}）` : "";
  if (!confirm(`确定从本机 Ollama 卸载模型「${modelId}」${sz} 吗？\n卸载后会立刻释放对应硬盘空间，日后随时可以重新一键拉取。`)) return;
  try {
    const res = await fetch("/api/models/delete_ollama", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: modelId }),
    });
    const d = await res.json();
    if (!res.ok || d.error) throw new Error(d.error || "卸载失败");
    if (typeof showToast === "function") showToast(`🗑️ 已卸载本地模型：${modelId}`);
    await refreshSetupCenterModal(false);
    if (typeof refreshServiceHealth === "function") refreshServiceHealth(false);
  } catch (e) {
    if (typeof showToast === "function") showToast("卸载失败：" + (e.message || e));
  }
}

async function _openSetupDir(kind) {
  try {
    await fetch("/api/models/open_dir", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind }),
    });
  } catch {}
}

const STUDIO_NSFW_AGE_CONFIRMED_KEY = "studio_nsfw_age_confirmed";

function _isNsfwAgeConfirmed() {
  try { return localStorage.getItem(STUDIO_NSFW_AGE_CONFIRMED_KEY) === "1"; } catch { return false; }
}

function _confirmNsfwAgeGate(packName) {
  return new Promise((resolve) => {
    const prev = document.getElementById("studioAgeGateModal");
    if (prev) prev.remove();
    const mask = document.createElement("div");
    mask.id = "studioAgeGateModal";
    mask.style.cssText = "position:fixed;inset:0;z-index:10020;background:rgba(4,7,14,0.82);backdrop-filter:blur(7px);display:flex;align-items:center;justify-content:center;padding:20px;";
    const done = (ok) => {
      if (ok) {
        try { localStorage.setItem(STUDIO_NSFW_AGE_CONFIRMED_KEY, "1"); } catch {}
      }
      mask.remove();
      resolve(!!ok);
    };
    mask.onclick = (e) => { if (e.target === mask) done(false); };
    mask.innerHTML = `
      <div style="width:min(460px,94vw);background:#121726;border:1px solid rgba(244,63,94,0.38);border-radius:16px;padding:20px 22px;color:#e6edf7;box-shadow:0 28px 70px rgba(0,0,0,0.68);font-family:inherit;">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
          <span style="display:inline-flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:10px;background:rgba(244,63,94,0.18);border:1px solid rgba(244,63,94,0.4);color:#fda4af;font-weight:800;font-size:13px;flex-shrink:0;">18+</span>
          <div>
            <div style="font-size:15.5px;font-weight:700;color:#fff;">成人内容（18+）扩展启用确认</div>
            <div style="font-size:11.5px;color:#fda4af;margin-top:2px;">即将启用：${escapeHtml(packName || "可选扩展包")}</div>
          </div>
        </div>
        <div style="font-size:12.5px;line-height:1.65;color:#cbd5e1;background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.07);border-radius:10px;padding:11px 13px;margin-bottom:14px;">
          <div>该可选扩展包包含成人向 / NSFW 提示词预设，<b>仅限年满 18 周岁的成年用户</b>在符合当地法律法规的前提下于本地离线使用。</div>
          <div style="margin-top:6px;color:#93a4be;font-size:11.5px;">启用后可在工作台顶栏随时切换「安全 / 全显 / NSFW」筛选，并支持 <code>Alt+B</code> 一键防社死毛玻璃；随时可在此窗口停用恢复纯 SFW 模式。</div>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:10px;">
          <button type="button" id="ageGateCancelBtn" style="padding:8px 14px;border-radius:9px;font-size:12.5px;font-weight:600;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#cbd5e1;">取消（保持停用）</button>
          <button type="button" id="ageGateConfirmBtn" style="padding:8px 15px;border-radius:9px;font-size:12.5px;font-weight:700;cursor:pointer;background:rgba(244,63,94,0.22);border:1px solid rgba(251,113,133,0.58);color:#ffe4e6;">我已满 18 周岁，确认启用</button>
        </div>
      </div>`;
    document.body.appendChild(mask);
    const cBtn = document.getElementById("ageGateCancelBtn");
    const okBtn = document.getElementById("ageGateConfirmBtn");
    if (cBtn) cBtn.onclick = () => done(false);
    if (okBtn) okBtn.onclick = () => done(true);
  });
}

function _setDlcModalStatus(html, isErr) {
  const stEl = document.getElementById("studioDlcModalStatus");
  if (!stEl) return;
  stEl.style.display = "block";
  if (isErr) {
    stEl.style.background = "rgba(239,68,68,0.16)";
    stEl.style.borderColor = "rgba(239,68,68,0.4)";
    stEl.style.color = "#fecaca";
  } else {
    stEl.style.background = "rgba(52,211,153,0.14)";
    stEl.style.borderColor = "rgba(52,211,153,0.34)";
    stEl.style.color = "#a7f3d0";
  }
  stEl.innerHTML = html;
}

async function _handleImportDlcZip(file) {
  if (!file) return;
  if (!String(file.name || "").toLowerCase().endsWith(".zip")) {
    _setDlcModalStatus("请拖入或选择标准的 <code>.zip</code> 扩展包文件。", true);
    return;
  }
  _setDlcModalStatus(`⏳ 正在校验并导入 <b>${escapeHtml(file.name)}</b>...`, false);
  try {
    const qs = `?age_confirmed=${_isNsfwAgeConfirmed() ? "1" : "0"}&filename=${encodeURIComponent(file.name || "pack.zip")}`;
    const res = await fetch("/api/packs/import" + qs, {
      method: "POST",
      headers: { "Content-Type": "application/zip" },
      body: file,
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || "导入失败");
    const pkRes = await fetch("/api/packs/bundle", { cache: "no-store" });
    if (pkRes.ok) applyStudioPackBundle(await pkRes.json());
    await _refreshDlcManagerList();

    const actWord = data.replaced ? "更新覆盖" : "导入安装";
    if (data.needs_age_confirm) {
      _setDlcModalStatus(`✅ 已${actWord} <b>${escapeHtml(data.name || data.pack_id)}</b>（共 ${data.file_count || 0} 个文件，当前保持停用，等待 18+ 确认）。`, false);
      const confirmed = await _confirmNsfwAgeGate(data.name || data.pack_id);
      if (confirmed) {
        await _toggleDlcPack(data.pack_id, true, true);
      }
      return;
    }
    _setDlcModalStatus(
      data.requires_restart
        ? `✅ 已${actWord} <b>${escapeHtml(data.name || data.pack_id)}</b>（${data.file_count || 0} 个文件）。该包包含核心角色配置，重启 8199 服务端后完全生效。`
        : `✅ 已${actWord} <b>${escapeHtml(data.name || data.pack_id)}</b>（${data.file_count || 0} 个文件）并热加载生效！正在刷新页面同步界面...`,
      false
    );
    if (!data.requires_restart && data.enabled) {
      setTimeout(() => { location.reload(); }, 500);
    }
  } catch (e) {
    _setDlcModalStatus("导入失败：" + escapeHtml(e.message || e), true);
  }
}

async function _toggleExportDlcPanel() {
  const box = document.getElementById("studioDlcExportBox");
  const info = document.getElementById("studioDlcExportInfo");
  if (!box) return;
  const open = box.style.display === "none";
  box.style.display = open ? "block" : "none";
  if (!open) return;
  if (info) info.textContent = "正在扫描您的自定义资产...";
  try {
    const res = await fetch("/api/packs/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pack_id: "my_custom_pack", preview_only: true }),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || "扫描失败");
    const c = d.counts || {};
    if (info) {
      info.innerHTML = d.total_items > 0
        ? `检测到 <b>${d.total_items}</b> 项自定义资产（角色 ${c.char_presets || 0} · 服设 ${c.wardrobe || 0} · 姿势 ${c.poses || 0} · 场景 ${c.scenes || 0} · 画风 ${c.styles || 0}；含 ${d.preview_count || 0} 张预览图、${d.skeleton_count || 0} 张骨架）`
        : `当前尚未检测到手动新增的自定义资产。先在角色馆 / 服设馆 / 姿势馆 / 画风馆新增条目后即可一键打包导出。`;
    }
  } catch (e) {
    if (info) info.textContent = "扫描失败：" + (e.message || e);
  }
}

let _STUDIO_DLC_TAB = "installed";
let _STUDIO_MARKET_STATE = { loaded: false, source: "local", repo: "", feature_issue_url: "", warning: "", packs: [] };
let _STUDIO_MARKET_CAT = "all";
let _STUDIO_LAST_SUBMIT_PREP = null;

function _switchDlcModalTab(tab) {
  _STUDIO_DLC_TAB = (tab === "market") ? "market" : "installed";
  const pInst = document.getElementById("studioDlcInstalledPane");
  const pMkt = document.getElementById("studioDlcMarketPane");
  const bInst = document.getElementById("studioDlcTabInstalled");
  const bMkt = document.getElementById("studioDlcTabMarket");
  if (pInst) pInst.style.display = (_STUDIO_DLC_TAB === "installed") ? "block" : "none";
  if (pMkt) pMkt.style.display = (_STUDIO_DLC_TAB === "market") ? "block" : "none";
  if (bInst) {
    const on = _STUDIO_DLC_TAB === "installed";
    bInst.style.background = on ? "rgba(95,160,255,0.20)" : "rgba(255,255,255,0.04)";
    bInst.style.borderColor = on ? "rgba(95,160,255,0.52)" : "rgba(255,255,255,0.10)";
    bInst.style.color = on ? "#e0f2fe" : "#94a3b8";
  }
  if (bMkt) {
    const on = _STUDIO_DLC_TAB === "market";
    bMkt.style.background = on ? "rgba(167,139,250,0.22)" : "rgba(255,255,255,0.04)";
    bMkt.style.borderColor = on ? "rgba(167,139,250,0.52)" : "rgba(255,255,255,0.10)";
    bMkt.style.color = on ? "#ede9fe" : "#94a3b8";
  }
  if (_STUDIO_DLC_TAB === "market" && !_STUDIO_MARKET_STATE.loaded) {
    _loadCommunityMarket(false);
  }
}

async function _runExportCustomDlcZip(opts) {
  const o = opts || {};
  const pid = (document.getElementById("expPackId")?.value || "my_custom_pack").trim();
  const name = (document.getElementById("expPackName")?.value || "").trim();
  const version = (document.getElementById("expPackVer")?.value || "1.0.0").trim();
  const author = (document.getElementById("expPackAuthor")?.value || "").trim();
  const description = (document.getElementById("expPackDesc")?.value || "").trim();
  _setDlcModalStatus(o.sfwOnly ? "⏳ 正在执行 SFW 脱敏扫描并打包扩展包..." : "⏳ 正在打包自定义资产与预览图...", false);
  try {
    const res = await fetch("/api/packs/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pack_id: pid,
        name,
        version,
        author,
        description,
        preview_only: false,
        sfw_only: !!o.sfwOnly,
        strip_local_paths: !!o.stripLocalPaths,
      }),
    });
    if (!res.ok) {
      let errMsg = "导出失败";
      try { const j = await res.json(); errMsg = j.error || errMsg; } catch {}
      throw new Error(errMsg);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${pid || "my_custom_pack"}_v${version || "1.0.0"}.zip`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    if (!o.silentSuccess) {
      _setDlcModalStatus(`✅ 已导出便携扩展包 <b>${escapeHtml(a.download)}</b>（含标准 manifest.json 与预览图，换机或分享后拖入上方即可一键导入）！`, false);
    }
    return { ok: true, filename: a.download };
  } catch (e) {
    _setDlcModalStatus("导出失败：" + escapeHtml(e.message || e), true);
    return { ok: false, error: e.message || String(e) };
  }
}

async function _runSubmitCommunityPack() {
  const pid = (document.getElementById("expPackId")?.value || "my_custom_pack").trim();
  const name = (document.getElementById("expPackName")?.value || "").trim();
  const version = (document.getElementById("expPackVer")?.value || "1.0.0").trim();
  const author = (document.getElementById("expPackAuthor")?.value || "").trim();
  const description = (document.getElementById("expPackDesc")?.value || "").trim();
  const repoInput = (document.getElementById("expSubmitRepo")?.value || "").trim();

  _setDlcModalStatus("⏳ 正在执行全年龄 (SFW) 脱敏体检与投稿准备...", false);
  try {
    const prepRes = await fetch("/api/packs/prepare_submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pack_id: pid, name, version, author, description, repo: repoInput }),
    });
    const prep = await prepRes.json();
    if (!prepRes.ok || !prep.ok) throw new Error(prep.error || "投稿准备失败");
    _STUDIO_LAST_SUBMIT_PREP = prep;

    if (!prep.total_items) {
      const msg = prep.skipped_nsfw_count > 0
        ? `检测到 ${prep.skipped_nsfw_count} 项资产触发了 SFW 过滤；公开社区投稿仅接受全年龄 (SFW) 内容。`
        : "当前尚未检测到可投稿的自定义资产，请先在角色/服设/姿势/画风馆中添加自定义项。";
      _setDlcModalStatus(msg, true);
      return;
    }

    const dl = await _runExportCustomDlcZip({ sfwOnly: true, stripLocalPaths: true, silentSuccess: true });
    if (!dl.ok) return;

    let copied = false;
    try {
      if (navigator.clipboard && prep.submission_markdown) {
        await navigator.clipboard.writeText(prep.submission_markdown);
        copied = true;
      }
    } catch {}

    const skipNote = prep.skipped_nsfw_count > 0 ? `（已自动跳过 ${prep.skipped_nsfw_count} 项非 SFW 条目）` : "";
    const fb = document.getElementById("studioDlcSubmitFallback");
    const mdEl = document.getElementById("studioDlcSubmitMd");
    if (mdEl) mdEl.value = prep.submission_markdown || "";

    if (prep.issue_url) {
      if (fb) fb.style.display = "none";
      window.open(prep.issue_url, "_blank", "noopener");
      _setDlcModalStatus(
        `✅ 已脱敏导出 <b>${escapeHtml(dl.filename)}</b>${skipNote}${copied ? "，并复制投稿摘要" : ""}！已为您打开预填好的 GitHub 投稿页——把刚下载的 <code>.zip</code> 拖进正文框点 Submit 即可。<a href="${escapeHtml(prep.issue_url)}" target="_blank" rel="noopener" style="color:#93c5fd;margin-left:6px;text-decoration:underline;">重新打开投稿页 →</a>`,
        false
      );
    } else {
      if (fb) fb.style.display = "block";
      _setDlcModalStatus(
        `✅ 已脱敏导出 <b>${escapeHtml(dl.filename)}</b>${skipNote}${copied ? "，投稿摘要已复制到剪贴板" : ""}！当前 <code>studio_config.json</code> 未填写 <code>update_repo</code>，请在下方输入仓库名一键跳转 GitHub，或直接复制摘要手动提交。`,
        false
      );
    }
  } catch (e) {
    _setDlcModalStatus("投稿准备失败：" + escapeHtml(e.message || e), true);
  }
}

function _openSubmitIssueWithManualRepo() {
  const rawRepo = (document.getElementById("expSubmitRepo")?.value || "").trim().replace(/^https?:\/\/github\.com\//i, "").replace(/\/+$/, "");
  if (!rawRepo || !rawRepo.includes("/")) {
    _setDlcModalStatus("请填写有效的 GitHub 仓库路径（格式：<code>owner/repo</code>）。", true);
    return;
  }
  const prep = _STUDIO_LAST_SUBMIT_PREP || {};
  const pid = prep.pack_id || (document.getElementById("expPackId")?.value || "my_custom_pack").trim();
  const name = prep.name || (document.getElementById("expPackName")?.value || pid).trim();
  const ver = prep.version || (document.getElementById("expPackVer")?.value || "1.0.0").trim();
  const md = (document.getElementById("studioDlcSubmitMd")?.value || prep.submission_markdown || "").slice(0, 2400);
  const qs = new URLSearchParams({
    template: "submit-asset-pack.yml",
    title: `[Community Pack] ${name} (v${ver})`,
    pack_id: pid,
    pack_name: name,
    pack_version: ver,
    summary: md,
  });
  window.open(`https://github.com/${rawRepo}/issues/new?${qs.toString()}`, "_blank", "noopener");
}

function _copySubmitMarkdown() {
  const mdEl = document.getElementById("studioDlcSubmitMd");
  const txt = mdEl ? mdEl.value : (_STUDIO_LAST_SUBMIT_PREP?.submission_markdown || "");
  if (!txt) return;
  navigator.clipboard?.writeText(txt).then(() => {
    _setDlcModalStatus("✅ 投稿摘要 Markdown 已复制到剪贴板！", false);
  }).catch(() => {});
}

function _openCommunitySubmitFlow() {
  _switchDlcModalTab("installed");
  const box = document.getElementById("studioDlcExportBox");
  if (box && box.style.display === "none") {
    _toggleExportDlcPanel();
  }
}

function _setMarketCategory(cat) {
  _STUDIO_MARKET_CAT = cat || "all";
  _renderCommunityMarketList();
}

async function _loadCommunityMarket(forceRefresh) {
  const listEl = document.getElementById("studioMarketList");
  const metaEl = document.getElementById("studioMarketMeta");
  if (listEl) listEl.innerHTML = `<div style="padding:18px;text-align:center;color:#93a4be;font-size:12.5px;">正在加载社区扩展市场...</div>`;
  try {
    const res = await fetch("/api/packs/community" + (forceRefresh ? "?refresh=1" : ""), { cache: "no-store" });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || "加载失败");
    _STUDIO_MARKET_STATE = {
      loaded: true,
      source: data.source || "local",
      repo: data.repo || "",
      feature_issue_url: data.feature_issue_url || "",
      warning: data.warning || "",
      packs: Array.isArray(data.packs) ? data.packs : [],
    };
    const featBtn = document.getElementById("studioMarketFeatureBtn");
    if (featBtn) {
      if (_STUDIO_MARKET_STATE.feature_issue_url) {
        featBtn.href = _STUDIO_MARKET_STATE.feature_issue_url;
        featBtn.style.display = "inline-flex";
      } else {
        featBtn.style.display = "none";
      }
    }
    if (metaEl) {
      const srcTag = _STUDIO_MARKET_STATE.source === "remote" ? "🌐 在线同步" : "📁 本地索引";
      const warnHtml = _STUDIO_MARKET_STATE.warning
        ? ` · <span style="color:#fbbf24;">${escapeHtml(_STUDIO_MARKET_STATE.warning)}</span>`
        : "";
      metaEl.innerHTML = `${srcTag} · 收录 <b>${_STUDIO_MARKET_STATE.packs.length}</b> 个全年龄 (SFW) 社区扩展包${warnHtml}`;
    }
    _renderCommunityMarketList();
  } catch (e) {
    if (listEl) listEl.innerHTML = `<div style="color:#fca5a5;font-size:12.5px;padding:14px;">社区扩展市场加载失败：${escapeHtml(e.message || e)}</div>`;
  }
}

function _renderCommunityMarketList() {
  const listEl = document.getElementById("studioMarketList");
  if (!listEl) return;
  const q = (document.getElementById("studioMarketSearch")?.value || "").trim().toLowerCase();
  const cat = _STUDIO_MARKET_CAT || "all";
  const lang = (window.StudioI18n && typeof window.StudioI18n.getLang === "function") ? window.StudioI18n.getLang() : "zh";

  document.querySelectorAll("[data-market-cat]").forEach(btn => {
    const active = btn.getAttribute("data-market-cat") === cat;
    btn.style.background = active ? "rgba(167,139,250,0.24)" : "rgba(255,255,255,0.04)";
    btn.style.borderColor = active ? "rgba(167,139,250,0.55)" : "rgba(255,255,255,0.10)";
    btn.style.color = active ? "#ede9fe" : "#94a3b8";
  });

  const allPacks = _STUDIO_MARKET_STATE.packs || [];
  const filtered = allPacks.filter(p => {
    if (cat !== "all" && String(p.category || "bundle").toLowerCase() !== cat) return false;
    if (!q) return true;
    const hay = [p.id, p.name, p.name_en, p.name_ja, p.author, p.description, p.description_en, p.description_ja, ...(p.tags || [])].join(" ").toLowerCase();
    return hay.includes(q);
  });

  if (!allPacks.length) {
    listEl.innerHTML = `
      <div style="padding:26px 20px;text-align:center;border:1px dashed rgba(167,139,250,0.34);border-radius:14px;background:rgba(167,139,250,0.05);">
        <div style="font-size:15px;font-weight:700;color:#e2e8f0;margin-bottom:6px;">🌱 社区精选扩展包正在征集中</div>
        <div style="font-size:12.5px;color:#9fb0c9;line-height:1.65;max-width:460px;margin:0 auto 14px;">
          你可以把自己整理的画风配方、服设部件、3D 姿势或角色设定一键脱敏打包并投稿至社区市场，经审核后将署名收录，供全球创作者一键安装。
        </div>
        <button type="button" onclick="_openCommunitySubmitFlow()" style="padding:8px 16px;border-radius:9px;font-size:12.5px;font-weight:700;cursor:pointer;background:rgba(167,139,250,0.22);border:1px solid rgba(167,139,250,0.52);color:#ede9fe;">✨ 成为首位投稿者（导出并投稿我的 DIY 资产）</button>
      </div>`;
    return;
  }

  if (!filtered.length) {
    listEl.innerHTML = `<div style="padding:20px;text-align:center;color:#93a4be;font-size:12.5px;border:1px dashed rgba(255,255,255,0.12);border-radius:12px;">没有匹配的社区扩展包，试试切换分类或清空搜索词。</div>`;
    return;
  }

  const catLabels = { style: "画风", wardrobe: "服设", pose: "姿势", character: "角色", scene: "场景", bundle: "综合" };
  listEl.innerHTML = filtered.map(p => {
    const idx = allPacks.indexOf(p);
    const title = (lang === "en" && p.name_en) ? p.name_en : ((lang === "ja" && p.name_ja) ? p.name_ja : p.name);
    const desc = (lang === "en" && p.description_en) ? p.description_en : ((lang === "ja" && p.description_ja) ? p.description_ja : p.description);
    const catLbl = catLabels[p.category] || "综合";
    const tagsHtml = (p.tags || []).slice(0, 5).map(t => `<span style="font-size:10.5px;padding:1px 6px;border-radius:5px;background:rgba(255,255,255,0.06);color:#94a3b8;">#${escapeHtml(t)}</span>`).join(" ");
    let btnHtml = "";
    if (!p.download_url) {
      btnHtml = `<span style="font-size:11.5px;color:#64748b;">暂无直链</span>`;
    } else if (p.installed && !p.has_update) {
      btnHtml = `<button type="button" onclick="_installRemoteCommunityPack(${idx})" style="flex-shrink:0;padding:7px 13px;border-radius:9px;font-size:12px;font-weight:600;cursor:pointer;border:1px solid rgba(52,211,153,0.4);background:rgba(16,185,129,0.14);color:#6ee7b7;">✅ 已安装 · 重装</button>`;
    } else if (p.has_update) {
      btnHtml = `<button type="button" onclick="_installRemoteCommunityPack(${idx})" style="flex-shrink:0;padding:7px 13px;border-radius:9px;font-size:12px;font-weight:700;cursor:pointer;border:1px solid rgba(250,204,21,0.52);background:rgba(250,204,21,0.18);color:#fef08a;">⬆️ 更新至 v${escapeHtml(p.version)}</button>`;
    } else {
      btnHtml = `<button type="button" onclick="_installRemoteCommunityPack(${idx})" style="flex-shrink:0;padding:7px 14px;border-radius:9px;font-size:12px;font-weight:700;cursor:pointer;border:1px solid rgba(167,139,250,0.52);background:rgba(167,139,250,0.22);color:#ede9fe;">⬇️ 一键安装</button>`;
    }
    const sizeText = p.size_kb > 0 ? ` · ${p.size_kb >= 1024 ? (p.size_kb / 1024).toFixed(1) + " MB" : p.size_kb + " KB"}` : "";
    return `
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:14px;padding:13px 15px;border-radius:12px;background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.10);">
        <div style="min-width:0;flex:1;">
          <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;">
            <strong style="font-size:14px;color:#f1f5f9;">${escapeHtml(title)}</strong>
            <span style="font-size:10.5px;padding:2px 7px;border-radius:999px;background:rgba(96,165,250,0.16);color:#93c5fd;border:1px solid rgba(96,165,250,0.28);">${catLbl}</span>
            ${p.featured ? `<span style="font-size:10.5px;padding:2px 7px;border-radius:999px;background:rgba(229,198,135,0.20);color:#fde68a;border:1px solid rgba(229,198,135,0.38);">精选</span>` : ""}
            <span style="font-size:11px;color:#7f91ad;">v${escapeHtml(p.version)} · by ${escapeHtml(p.author)}${sizeText}</span>
          </div>
          ${desc ? `<div style="font-size:12px;color:#9fb0c9;margin-top:5px;line-height:1.5;">${escapeHtml(desc)}</div>` : ""}
          ${tagsHtml ? `<div style="margin-top:7px;display:flex;gap:5px;flex-wrap:wrap;">${tagsHtml}</div>` : ""}
        </div>
        ${btnHtml}
      </div>`;
  }).join("");
}

async function _installRemoteCommunityPack(idx) {
  const pack = (_STUDIO_MARKET_STATE.packs || [])[idx];
  if (!pack || !pack.download_url) return;
  _setDlcModalStatus(`⏳ 正在从社区源安全下载并校验 <b>${escapeHtml(pack.name)}</b> (v${escapeHtml(pack.version)})...`, false);
  try {
    const res = await fetch("/api/packs/install_remote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        download_url: pack.download_url,
        sha256: pack.sha256 || "",
        age_confirmed: _isNsfwAgeConfirmed(),
      }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || "安装失败");
    const pkRes = await fetch("/api/packs/bundle", { cache: "no-store" });
    if (pkRes.ok) applyStudioPackBundle(await pkRes.json());
    await _refreshDlcManagerList();
    await _loadCommunityMarket(false);
    _setDlcModalStatus(
      `✅ 已从社区市场安装 <b>${escapeHtml(data.name || pack.name)}</b>（${data.file_count || 0} 个文件）并热加载生效！`,
      false
    );
  } catch (e) {
    _setDlcModalStatus("社区包安装失败：" + escapeHtml(e.message || e), true);
  }
}

async function openDlcManagerModal() {
  let overlay = document.getElementById("studioDlcManagerModal");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "studioDlcManagerModal";
    overlay.style.cssText = "position:fixed;inset:0;z-index:9998;background:rgba(4,7,14,0.74);backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:20px;";
    overlay.onclick = (e) => { if (e.target === overlay) overlay.style.display = "none"; };
    overlay.innerHTML = `
      <div style="width:min(680px,96vw);max-height:86vh;overflow:auto;background:#111624;border:1px solid rgba(255,255,255,0.12);border-radius:16px;padding:20px 22px;color:#e6edf7;box-shadow:0 24px 60px rgba(0,0,0,0.55);font-family:inherit;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px;">
          <div>
            <div style="font-size:17px;font-weight:700;letter-spacing:0.2px;">🧩 官方可选 DLC 与扩展包管理</div>
            <div style="font-size:12px;color:#93a4be;margin-top:3px;">导入或解压扩展包至 <code style="background:rgba(255,255,255,0.08);padding:1px 5px;border-radius:4px;">packs/&lt;pack_id&gt;/</code> 即可热插拔挂载；随时可一键停用或删除文件夹卸载。</div>
          </div>
          <button type="button" onclick="document.getElementById('studioDlcManagerModal').style.display='none'" style="background:rgba(255,255,255,0.07);color:#cbd5e1;border:1px solid rgba(255,255,255,0.12);border-radius:8px;width:32px;height:32px;cursor:pointer;font-size:15px;">✕</button>
        </div>
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px;border-bottom:1px solid rgba(255,255,255,0.08);padding-bottom:10px;">
          <button type="button" id="studioDlcTabInstalled" onclick="_switchDlcModalTab('installed')" style="padding:6px 13px;border-radius:9px;font-size:12.5px;font-weight:600;cursor:pointer;background:rgba(95,160,255,0.20);border:1px solid rgba(95,160,255,0.52);color:#e0f2fe;">📦 已安装与本地 DIY</button>
          <button type="button" id="studioDlcTabMarket" onclick="_switchDlcModalTab('market')" style="padding:6px 13px;border-radius:9px;font-size:12.5px;font-weight:600;cursor:pointer;background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.10);color:#94a3b8;">🌐 社区扩展市场</button>
          <a href="/api/schema" target="_blank" style="margin-left:auto;font-size:11.5px;color:#8fa1bd;text-decoration:none;border-bottom:1px dashed rgba(148,163,184,0.35);">🔌 查看官方 API / AI 协同 Schema →</a>
        </div>
        <div id="studioDlcModalStatus" style="display:none;margin:0 0 10px 0;padding:9px 12px;border-radius:9px;font-size:12px;line-height:1.55;background:rgba(52,211,153,0.14);border:1px solid rgba(52,211,153,0.34);color:#a7f3d0;"></div>

        <div id="studioDlcInstalledPane">
          <div id="studioDlcDropZone" style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 14px;margin-bottom:10px;border-radius:11px;border:1px dashed rgba(148,163,184,0.34);background:rgba(255,255,255,0.025);cursor:pointer;transition:border-color 0.15s ease,background 0.15s ease;">
            <div style="min-width:0;flex:1;">
              <div style="font-size:12.5px;font-weight:600;color:#e2e8f0;">📦 导入本地扩展包 (.zip)</div>
              <div style="font-size:11.5px;color:#8fa1bd;margin-top:2px;">拖入或点击选择社区 / 自制扩展包（角色包、服设包、画风包或功能 DLC），自动校验并安装</div>
            </div>
            <button type="button" id="studioDlcImportBtn" style="flex-shrink:0;padding:6px 12px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(95,160,255,0.16);border:1px solid rgba(95,160,255,0.42);color:#cfe4ff;">选择 .zip</button>
            <input type="file" id="studioDlcZipInput" accept=".zip,application/zip" style="display:none;" />
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <button type="button" onclick="_toggleExportDlcPanel()" style="padding:5px 11px;border-radius:8px;font-size:11.5px;font-weight:600;cursor:pointer;background:rgba(229,198,135,0.12);border:1px solid rgba(229,198,135,0.34);color:#f3ddb0;">📤 导出 / 投稿我的 DIY 自定义资产 (.zip)</button>
            <span style="font-size:11px;color:#7f91ad;">支持本地备份或一键脱敏投稿至 GitHub 社区库</span>
          </div>
          <div id="studioDlcExportBox" style="display:none;padding:12px 14px;margin-bottom:10px;border-radius:11px;background:rgba(255,255,255,0.025);border:1px solid rgba(229,198,135,0.24);">
            <div id="studioDlcExportInfo" style="font-size:12px;color:#cbd5e1;margin-bottom:9px;line-height:1.5;"></div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
              <input type="text" id="expPackId" value="my_custom_pack" placeholder="包 ID（英文/数字/下划线）" style="padding:6px 9px;border-radius:7px;background:#0c111d;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
              <input type="text" id="expPackName" placeholder="扩展包显示名称（如：我的角色与画风包）" style="padding:6px 9px;border-radius:7px;background:#0c111d;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
              <input type="text" id="expPackVer" value="1.0.0" placeholder="版本号（如 1.0.0）" style="padding:6px 9px;border-radius:7px;background:#0c111d;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
              <input type="text" id="expPackAuthor" placeholder="作者署名（可选）" style="padding:6px 9px;border-radius:7px;background:#0c111d;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
              <input type="text" id="expPackDesc" placeholder="扩展包简介（可选）" style="flex:1;min-width:180px;padding:6px 9px;border-radius:7px;background:#0c111d;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
              <button type="button" onclick="_runExportCustomDlcZip()" style="flex-shrink:0;padding:6px 12px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(229,198,135,0.18);border:1px solid rgba(229,198,135,0.44);color:#fde68a;">打包并下载 .zip</button>
              <button type="button" onclick="_runSubmitCommunityPack()" style="flex-shrink:0;padding:6px 12px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer;background:rgba(167,139,250,0.22);border:1px solid rgba(167,139,250,0.52);color:#ede9fe;">✨ 脱敏打包并投稿社区</button>
            </div>
            <div id="studioDlcSubmitFallback" style="display:none;margin-top:10px;padding-top:10px;border-top:1px dashed rgba(255,255,255,0.12);">
              <div style="display:flex;gap:8px;align-items:center;margin-bottom:7px;flex-wrap:wrap;">
                <input type="text" id="expSubmitRepo" placeholder="输入 GitHub 仓库（如 owner/repo）" style="flex:1;min-width:200px;padding:6px 9px;border-radius:7px;background:#0c111d;border:1px solid rgba(167,139,250,0.35);color:#e6edf7;font-size:12px;" />
                <button type="button" onclick="_openSubmitIssueWithManualRepo()" style="padding:6px 12px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(167,139,250,0.22);border:1px solid rgba(167,139,250,0.52);color:#ede9fe;">打开 GitHub 投稿页 →</button>
                <button type="button" onclick="_copySubmitMarkdown()" style="padding:6px 11px;border-radius:8px;font-size:12px;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#cbd5e1;">📋 复制摘要</button>
              </div>
              <textarea id="studioDlcSubmitMd" rows="4" readonly style="width:100%;box-sizing:border-box;padding:8px 10px;border-radius:8px;background:#090d16;border:1px solid rgba(255,255,255,0.10);color:#cbd5e1;font-size:11.5px;font-family:ui-monospace,Consolas,monospace;resize:vertical;"></textarea>
            </div>
          </div>
          <div id="studioDlcModalList" style="display:flex;flex-direction:column;gap:10px;margin-top:12px;">加载中...</div>
        </div>

        <div id="studioDlcMarketPane" style="display:none;">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <input type="text" id="studioMarketSearch" oninput="_renderCommunityMarketList()" placeholder="搜索社区扩展包名称、作者或标签..." style="flex:1;min-width:200px;padding:7px 10px;border-radius:8px;background:#0c111d;border:1px solid rgba(255,255,255,0.12);color:#e6edf7;font-size:12px;" />
            <button type="button" onclick="_loadCommunityMarket(true)" style="padding:7px 11px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.14);color:#cbd5e1;">🔄 刷新列表</button>
            <button type="button" onclick="_openCommunitySubmitFlow()" style="padding:7px 11px;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer;background:rgba(167,139,250,0.18);border:1px solid rgba(167,139,250,0.42);color:#ede9fe;">✨ 投稿我的包</button>
            <a id="studioMarketFeatureBtn" href="#" target="_blank" rel="noopener" style="display:none;align-items:center;padding:7px 11px;border-radius:8px;font-size:12px;font-weight:600;text-decoration:none;background:rgba(95,160,255,0.14);border:1px solid rgba(95,160,255,0.34);color:#bfdbfe;">💡 提功能建议</a>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
            <button type="button" data-market-cat="all" onclick="_setMarketCategory('all')" style="padding:4px 10px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid rgba(167,139,250,0.55);background:rgba(167,139,250,0.24);color:#ede9fe;">全部</button>
            <button type="button" data-market-cat="style" onclick="_setMarketCategory('style')" style="padding:4px 10px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid rgba(255,255,255,0.10);background:rgba(255,255,255,0.04);color:#94a3b8;">画风</button>
            <button type="button" data-market-cat="wardrobe" onclick="_setMarketCategory('wardrobe')" style="padding:4px 10px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid rgba(255,255,255,0.10);background:rgba(255,255,255,0.04);color:#94a3b8;">服设</button>
            <button type="button" data-market-cat="pose" onclick="_setMarketCategory('pose')" style="padding:4px 10px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid rgba(255,255,255,0.10);background:rgba(255,255,255,0.04);color:#94a3b8;">姿势</button>
            <button type="button" data-market-cat="character" onclick="_setMarketCategory('character')" style="padding:4px 10px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid rgba(255,255,255,0.10);background:rgba(255,255,255,0.04);color:#94a3b8;">角色</button>
            <button type="button" data-market-cat="scene" onclick="_setMarketCategory('scene')" style="padding:4px 10px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid rgba(255,255,255,0.10);background:rgba(255,255,255,0.04);color:#94a3b8;">场景</button>
            <button type="button" data-market-cat="bundle" onclick="_setMarketCategory('bundle')" style="padding:4px 10px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid rgba(255,255,255,0.10);background:rgba(255,255,255,0.04);color:#94a3b8;">综合</button>
          </div>
          <div id="studioMarketMeta" style="font-size:11.5px;color:#8fa1bd;margin-bottom:10px;"></div>
          <div id="studioMarketList" style="display:flex;flex-direction:column;gap:10px;"></div>
        </div>
      </div>`;
    document.body.appendChild(overlay);
    const dz = document.getElementById("studioDlcDropZone");
    const inp = document.getElementById("studioDlcZipInput");
    const btn = document.getElementById("studioDlcImportBtn");
    if (dz && inp) {
      dz.onclick = (e) => { if (e.target !== inp) inp.click(); };
      if (btn) btn.onclick = (e) => { e.stopPropagation(); inp.click(); };
      inp.onchange = () => {
        const f = inp.files && inp.files[0];
        inp.value = "";
        if (f) _handleImportDlcZip(f);
      };
      dz.ondragover = (e) => {
        e.preventDefault();
        dz.style.borderColor = "rgba(96,165,250,0.72)";
        dz.style.background = "rgba(59,130,246,0.11)";
      };
      dz.ondragleave = () => {
        dz.style.borderColor = "rgba(148,163,184,0.34)";
        dz.style.background = "rgba(255,255,255,0.025)";
      };
      dz.ondrop = (e) => {
        e.preventDefault();
        dz.style.borderColor = "rgba(148,163,184,0.34)";
        dz.style.background = "rgba(255,255,255,0.025)";
        const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
        if (f) _handleImportDlcZip(f);
      };
    }
  }
  overlay.style.display = "flex";
  _switchDlcModalTab(_STUDIO_DLC_TAB);
  await _refreshDlcManagerList();
}

async function _refreshDlcManagerList() {
  const listEl = document.getElementById("studioDlcModalList");
  if (!listEl) return;
  try {
    const res = await fetch("/api/packs/list", { cache: "no-store" });
    const data = await res.json();
    const packs = Array.isArray(data.packs) ? data.packs : [];
    STUDIO_PACK_CAPS.allPacks = packs;
    if (!packs.length) {
      listEl.innerHTML = `<div style="padding:22px;text-align:center;color:#93a4be;border:1px dashed rgba(255,255,255,0.12);border-radius:12px;font-size:13px;">当前 <code style="color:#cbd5e1;">packs/</code> 目录下尚未安装扩展包或官方 DLC。</div>`;
      return;
    }
    listEl.innerHTML = packs.map(p => {
      const isOff = !!p.official_dlc;
      const isNsfwPack = !!p.enables_nsfw_filter;
      const badge = isNsfwPack
        ? `<span style="font-size:10.5px;padding:2px 7px;border-radius:999px;background:rgba(244,63,94,0.18);color:#fda4af;border:1px solid rgba(244,63,94,0.36);font-weight:600;">NSFW 可选 DLC</span>`
        : (isOff
          ? `<span style="font-size:10.5px;padding:2px 7px;border-radius:999px;background:rgba(167,139,250,0.22);color:#d8b4fe;border:1px solid rgba(167,139,250,0.35);font-weight:600;">官方可选 DLC</span>`
          : `<span style="font-size:10.5px;padding:2px 7px;border-radius:999px;background:rgba(96,165,250,0.16);color:#93c5fd;border:1px solid rgba(96,165,250,0.28);">私有扩展包</span>`);
      const pageLinks = (p.pages || []).map(pg =>
        p.enabled
          ? `<a href="${escapeHtml(pg.url)}" style="color:#c4b5fd;text-decoration:none;font-size:11.5px;background:rgba(167,139,250,0.12);padding:2px 8px;border-radius:6px;border:1px solid rgba(167,139,250,0.25);">打开：${escapeHtml(pg.label)} →</a>`
          : `<span style="color:#64748b;font-size:11.5px;">含页面：${escapeHtml(pg.label)}（已停用）</span>`
      ).join(" ");
      return `
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:14px;padding:13px 15px;border-radius:12px;background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,${p.enabled ? '0.12' : '0.06'});opacity:${p.enabled ? '1' : '0.72'};">
          <div style="min-width:0;flex:1;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong style="font-size:14px;color:#f1f5f9;">${escapeHtml(p.name)}</strong>
              ${badge}
              <span style="font-size:11px;color:#7f91ad;">v${escapeHtml(p.version)} · <code>${escapeHtml(p.id)}</code></span>
            </div>
            ${p.description ? `<div style="font-size:12px;color:#9fb0c9;margin-top:5px;line-height:1.5;">${escapeHtml(p.description)}</div>` : ""}
            ${pageLinks ? `<div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;">${pageLinks}</div>` : ""}
          </div>
          <button type="button" onclick="_toggleDlcPack('${escapeHtml(p.id)}', ${p.enabled ? "false" : "true"})"
            style="flex-shrink:0;padding:7px 14px;border-radius:9px;font-size:12px;font-weight:600;cursor:pointer;border:1px solid ${p.enabled ? "rgba(52,211,153,0.45)" : "rgba(148,163,184,0.3)"};background:${p.enabled ? "rgba(16,185,129,0.20)" : "rgba(255,255,255,0.06)"};color:${p.enabled ? "#6ee7b7" : "#cbd5e1"};">
            ${p.enabled ? "已启用 · 点击停用" : "已停用 · 点击启用"}
          </button>
        </div>`;
    }).join("");
  } catch (e) {
    listEl.innerHTML = `<div style="color:#fca5a5;font-size:12.5px;">读取扩展包列表失败：${escapeHtml(e.message || e)}</div>`;
  }
}

async function _toggleDlcPack(packId, enabled, skipAgeCheck) {
  try {
    if (enabled && !skipAgeCheck && !_isNsfwAgeConfirmed()) {
      const targetPack = (STUDIO_PACK_CAPS.allPacks || []).find(p => p && p.id === packId);
      if (targetPack && targetPack.enables_nsfw_filter) {
        const confirmed = await _confirmNsfwAgeGate(targetPack.name || packId);
        if (!confirmed) {
          _setDlcModalStatus(`已取消启用 <b>${escapeHtml(targetPack.name || packId)}</b>，继续保持停用状态。`, false);
          return;
        }
      }
    }
    const res = await fetch("/api/packs/toggle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pack_id: packId, enabled: !!enabled }),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "切换失败");
    const pkRes = await fetch("/api/packs/bundle", { cache: "no-store" });
    if (pkRes.ok) applyStudioPackBundle(await pkRes.json());
    await _refreshDlcManagerList();
    _setDlcModalStatus(
      data.requires_restart
        ? `✅ 已${enabled ? "启用" : "停用"} <b>${escapeHtml(packId)}</b>。该包包含核心角色配置，重启 8199 服务端后完全生效。`
        : `✅ 已${enabled ? "启用" : "停用"} <b>${escapeHtml(packId)}</b>，后端词库与防串染规则已即时生效！正在刷新页面同步界面...`,
      false
    );
    if (!data.requires_restart) {
      setTimeout(() => { location.reload(); }, 450);
    }
  } catch (e) {
    _setDlcModalStatus("切换失败：" + escapeHtml(e.message || e), true);
  }
}

// Auto-hydrate live asset counts, favicon, DLC rail entries & AGY top-left cluster on Workspace Rail pages (workbench / composer)
if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => {
    if (!document.querySelector('link[rel="icon"]')) {
      const lnk = document.createElement("link");
      lnk.rel = "icon";
      lnk.type = "image/svg+xml";
      lnk.href = "/static/brand/xingying_logo_v2_favicon.svg";
      document.head.appendChild(lnk);
    }
    if (!document.getElementById("sidebarMount")) {
      const wbTopbar = document.querySelector(".wb2-topbar");
      if (wbTopbar) {
        _agyCurrentPageKey = (location.pathname.indexOf("composer") >= 0) ? "composer" : "workbench";
        _mountAgyClusterIntoTopbar(wbTopbar);
        _ensureAgyBackdrop();
        _syncAgySidebarUI(_getInitialSidebarOpen());
  if (window.StudioUiScale && typeof window.StudioUiScale.apply === "function") {
    window.StudioUiScale.apply();
  }
  if (window.StudioI18n && typeof window.StudioI18n.apply === "function") {
    window.StudioI18n.apply();
  }
        const rail = document.querySelector(".wb2-rail");
        if (rail && !rail.querySelector(".wb2-rail-top-lbl")) {
          const lbl = document.createElement("div");
          lbl.className = "nav-section-label wb2-rail-top-lbl";
          lbl.textContent = "主工作区";
          const firstLink = rail.querySelector(".wb2-rail-item");
          if (firstLink) rail.insertBefore(lbl, firstLink);
        }
        const railBottom = document.querySelector(".wb2-rail-bottom");
        if (railBottom && !document.getElementById("sidebarUpdateSlot")) {
          const upd = document.createElement("div");
          upd.id = "sidebarUpdateSlot";
          upd.style.marginTop = "6px";
          railBottom.appendChild(upd);
          _checkStudioUpdate();
        }
        if (typeof requestAnimationFrame === "function") {
          requestAnimationFrame(() => document.body.classList.add("sidebar-ready"));
        } else {
          document.body.classList.add("sidebar-ready");
        }
      }
      if (document.querySelector(".wb2-rail [data-nav-cnt]")) {
        _fetchStudioHealthShared().then(d => { if (d) _hydrateNavCountsFromHealth(d); });
      }
    }
    if (!STUDIO_PACK_CAPS.loaded) {
      fetch("/api/packs/bundle", { cache: "no-store" })
        .then(r => r.ok ? r.json() : null)
        .then(b => { if (b) applyStudioPackBundle(b); })
        .catch(() => {});
    } else {
      _renderDlcNavSlots();
    }
  });
}

function _syncSidebarCfUI() {
  const row = document.getElementById("sidebarCfRow");
  if (row && STUDIO_PACK_CAPS.loaded) row.style.display = STUDIO_PACK_CAPS.enablesNsfwFilter ? "flex" : "none";
  const host = document.getElementById("sidebarCfSeg");
  if (!host) return;
  const cur = StudioStore.getContentFilter();
  host.querySelectorAll("button[data-cf]").forEach(b => {
    const k = b.dataset.cf;
    const act = k === cur;
    if (act && k === "sfw") { b.style.background = "rgba(16,185,129,0.24)"; b.style.color = "#6ee7b7"; }
    else if (act && k === "nsfw") { b.style.background = "rgba(244,63,94,0.26)"; b.style.color = "#fda4af"; }
    else if (act) { b.style.background = "rgba(95,160,255,0.24)"; b.style.color = "#dbeafe"; }
    else { b.style.background = "transparent"; b.style.color = "#7e8faa"; }
  });
}

function setGlobalContentFilter(mode) {
  const valid = (mode === "sfw" || mode === "nsfw") ? mode : "all";
  StudioStore.set({ contentFilter: valid });
  _syncSidebarCfUI();
  if (typeof window.onContentFilterChanged === "function") window.onContentFilterChanged(valid);
  const labels = { sfw: "安全模式（仅常规）", all: "全显模式（全部）", nsfw: "仅限 NSFW 模式" };
  showToast("内容筛选：" + labels[valid]);
}

const _RELEASE_VERSION = "3.0.0";
const _UPDATE_CACHE_KEY = "studio_update_cache_" + _RELEASE_VERSION;
let _studioUpdateInfo = null;
let _studioAnnouncements = [];
const _DISMISSED_NOTICE_KEY = "studio_dismissed_notices_v1";

function _getStudioUiLang() {
  try {
    if (window.StudioI18n && typeof window.StudioI18n.getLang === "function") {
      return window.StudioI18n.getLang() || "zh";
    }
  } catch (e) {}
  return "zh";
}

function _pickLocalizedField(obj, baseKey, lang) {
  if (!obj || typeof obj !== "object") return "";
  if (lang === "en") return String(obj[baseKey + "_en"] || obj[baseKey] || "").trim();
  if (lang === "ja") return String(obj[baseKey + "_ja"] || obj[baseKey + "_en"] || obj[baseKey] || "").trim();
  return String(obj[baseKey] || obj[baseKey + "_en"] || "").trim();
}

function _getDismissedNoticeIds() {
  try {
    const raw = localStorage.getItem(_DISMISSED_NOTICE_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    return Array.isArray(arr) ? arr : [];
  } catch (e) {
    return [];
  }
}

function _dismissNoticeId(id) {
  if (!id) return;
  try {
    const list = _getDismissedNoticeIds();
    if (!list.includes(id)) {
      list.push(id);
      localStorage.setItem(_DISMISSED_NOTICE_KEY, JSON.stringify(list.slice(-30)));
    }
  } catch (e) {}
}

function _escapeSafeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function _renderSafeMarkdown(rawText, lang) {
  let text = String(rawText || "").replace(/\r\n/g, "\n").trim();
  if (!text) return "";

  // CJK headings cannot be matched with an ASCII word boundary.
  const headings = [...text.matchAll(/^##[ \t]+(简体中文|English|日本語)[ \t]*$/gm)];
  if (headings.length >= 2) {
    const label = {zh: "简体中文", en: "English", ja: "日本語"}[lang];
    const current = headings.find(h => h[1] === label) || headings.find(h => h[1] === "English") || headings[0];
    const next = headings[headings.indexOf(current) + 1];
    const table = text.search(/^### Release Packages & SHA-256 Checksums[ \t]*$/m);
    const stop = next ? next.index : text.length;
    const start = current.index + current[0].length;
    text = table > start
      ? text.slice(start, Math.min(stop, table)).trim() + "\n\n" + text.slice(table)
      : text.slice(start, stop).trim();
  }

  const inlineFmt = (escaped) => {
    let out = escaped.replace(/`([^`]+)`/g, (_, code) => (
      `<code style="background:rgba(255,255,255,.08);padding:1px 5px;border-radius:4px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px;color:#e2e8f0;">${code}</code>`
    ));
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong style=\"color:#f8fafc;font-weight:600;\">$1</strong>");
    out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => (
      `<a href="${url}" target="_blank" rel="noopener noreferrer" style="color:#7dd3fc;text-decoration:underline;">${label}</a>`
    ));
    return out;
  };

  const lines = text.split("\n");
  const blocks = [];
  let i = 0;

  const parseCells = (line) => line.replace(/^\||\|$/g, "").split("|").map(c => c.trim());
  const isSepRow = (line) => /^\|?[\s:|-]+\|[\s:|-]*$/.test(line.trim()) && line.includes("---");

  while (i < lines.length) {
    const rawLine = lines[i];
    const trim = rawLine.trim();
    if (!trim) {
      i++;
      continue;
    }
    if (/^(\[简体中文\]\(#.*\)|---+$|\*\*\*+$)/.test(trim)) {
      if (/^---+$|^\*\*\*+$/.test(trim)) {
        blocks.push("<hr style=\"border:none;border-top:1px solid rgba(255,255,255,.08);margin:10px 0;\">");
      }
      i++;
      continue;
    }
    if (/^###\s+/.test(trim)) {
      const h = inlineFmt(_escapeSafeHtml(trim.replace(/^###\s+/, "")));
      blocks.push(`<div style="font-size:13px;font-weight:700;color:#93c5fd;margin:10px 0 4px;">${h}</div>`);
      i++;
      continue;
    }
    if (/^##?\s+/.test(trim)) {
      const h = inlineFmt(_escapeSafeHtml(trim.replace(/^##?\s+/, "")));
      blocks.push(`<div style="font-size:14px;font-weight:700;color:#f1f5f9;margin:10px 0 6px;">${h}</div>`);
      i++;
      continue;
    }
    // Markdown table
    if (trim.startsWith("|") && trim.includes("|", 1) && i + 1 < lines.length && isSepRow(lines[i + 1])) {
      const headers = parseCells(trim);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(parseCells(lines[i].trim()));
        i++;
      }
      const thHtml = headers.map(h => `<th style="text-align:left;padding:6px 8px;background:rgba(255,255,255,.05);color:#cbd5e1;font-weight:600;border-bottom:1px solid rgba(255,255,255,.1);white-space:nowrap;">${inlineFmt(_escapeSafeHtml(h))}</th>`).join("");
      const trHtml = rows.map(r => (
        "<tr>" + r.map(c => `<td style="padding:5px 8px;border-bottom:1px solid rgba(255,255,255,.06);color:#cbd5e1;word-break:break-all;">${inlineFmt(_escapeSafeHtml(c))}</td>`).join("") + "</tr>"
      )).join("");
      blocks.push(`<div style="overflow-x:auto;margin:8px 0;border:1px solid rgba(255,255,255,.08);border-radius:8px;"><table style="width:100%;border-collapse:collapse;font-size:11.5px;"><thead><tr>${thHtml}</tr></thead><tbody>${trHtml}</tbody></table></div>`);
      continue;
    }
    // Unordered list
    if (/^[-*]\s+/.test(trim)) {
      const items = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        const li = inlineFmt(_escapeSafeHtml(lines[i].trim().replace(/^[-*]\s+/, "")));
        items.push(`<li style="margin:3px 0;line-height:1.55;">${li}</li>`);
        i++;
      }
      blocks.push(`<ul style="margin:4px 0 6px;padding-left:18px;color:#dbe4f0;">${items.join("")}</ul>`);
      continue;
    }
    // Ordered list
    if (/^\d+\.\s+/.test(trim)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        const li = inlineFmt(_escapeSafeHtml(lines[i].trim().replace(/^\d+\.\s+/, "")));
        items.push(`<li style="margin:3px 0;line-height:1.55;">${li}</li>`);
        i++;
      }
      blocks.push(`<ol style="margin:4px 0 6px;padding-left:20px;color:#dbe4f0;">${items.join("")}</ol>`);
      continue;
    }
    blocks.push(`<p style="margin:4px 0;line-height:1.6;color:#cbd5e1;">${inlineFmt(_escapeSafeHtml(trim))}</p>`);
    i++;
  }
  return blocks.join("");
}

function _pickFeaturedAnnouncement(announcements) {
  const list = Array.isArray(announcements) ? announcements : [];
  if (!list.length) return null;
  const dismissed = _getDismissedNoticeIds();
  const active = list.filter(a => a && a.id && !dismissed.includes(a.id));
  if (!active.length) return null;
  return active.find(a => a.pinned) || active[0];
}

function _renderUpdatePill(info, announcements) {
  if (info) _studioUpdateInfo = info;
  if (Array.isArray(announcements)) _studioAnnouncements = announcements;
  const curInfo = _studioUpdateInfo || info || {};
  const slot = document.getElementById("sidebarUpdateSlot");
  if (!slot) return;

  const lang = _getStudioUiLang();
  const ver = curInfo.current_version || _RELEASE_VERSION;
  const featured = _pickFeaturedAnnouncement(_studioAnnouncements);

  let noticeHtml = "";
  if (featured) {
    const nTitle = _escapeSafeHtml(_pickLocalizedField(featured, "title", lang));
    const isWarn = featured.level === "warn" || featured.level === "important";
    const borderClr = isWarn ? "rgba(251,191,36,.35)" : "rgba(129,140,248,.32)";
    const bgClr = isWarn ? "rgba(245,158,11,.10)" : "rgba(99,102,241,.10)";
    const txtClr = isWarn ? "#fde68a" : "#dbeafe";
    noticeHtml = `
      <div id="sidebarNoticeCard" style="margin-bottom:6px;padding:6px 8px;border-radius:9px;border:1px solid ${borderClr};background:${bgClr};color:${txtClr};font-size:11px;display:flex;align-items:flex-start;justify-content:space-between;gap:6px;cursor:pointer;line-height:1.4;" title="${nTitle}">
        <span style="overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;">📢 ${nTitle}</span>
        <button id="btnDismissNotice" type="button" style="background:none;border:none;color:inherit;opacity:.65;font-size:12px;line-height:1;padding:0 2px;cursor:pointer;flex-shrink:0;" title="收起">✕</button>
      </div>
    `;
  }

  let verBtnHtml = "";
  if (curInfo.enabled && curInfo.has_update) {
    verBtnHtml = `
      <button id="btnOpenUpdateModal" type="button" style="width:100%;padding:8px 10px;border-radius:10px;border:1px solid rgba(78,195,247,.45);background:linear-gradient(135deg,rgba(78,195,247,.16),rgba(99,102,241,.18));color:#e6f4ff;font-size:12px;font-weight:600;cursor:pointer;display:flex;align-items:center;justify-content:space-between;">
        <span>🔔 发现新版 v${_escapeSafeHtml(curInfo.latest_version)}</span>
        <span style="font-size:11px;opacity:.85;">更新 →</span>
      </button>
    `;
  } else {
    const labelLog = lang === "en" ? "Release Notes" : (lang === "ja" ? "更新履歴" : "更新日志");
    verBtnHtml = `
      <button id="btnOpenUpdateModal" type="button" style="width:100%;padding:5px 8px;border-radius:8px;border:1px solid rgba(255,255,255,.07);background:rgba(255,255,255,.02);color:var(--text-muted,#8fa3bf);font-size:11px;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:6px;transition:all .15s;">
        <span>v${_escapeSafeHtml(ver)}</span>
        <span style="opacity:.45;">·</span>
        <span>${labelLog}</span>
      </button>
    `;
  }

  slot.innerHTML = noticeHtml + verBtnHtml;
  const nCard = document.getElementById("sidebarNoticeCard");
  if (nCard) {
    nCard.onclick = () => _openUpdateModal(_studioUpdateInfo, _studioAnnouncements);
  }
  const dBtn = document.getElementById("btnDismissNotice");
  if (dBtn && featured) {
    dBtn.onclick = (e) => {
      e.stopPropagation();
      _dismissNoticeId(featured.id);
      _renderUpdatePill(_studioUpdateInfo, _studioAnnouncements);
    };
  }
  const btn = document.getElementById("btnOpenUpdateModal");
  if (btn) btn.onclick = () => _openUpdateModal(_studioUpdateInfo, _studioAnnouncements);
}

function _openUpdateModal(info, announcements, opts) {
  if (info) _studioUpdateInfo = info;
  if (Array.isArray(announcements)) _studioAnnouncements = announcements;
  const curInfo = _studioUpdateInfo || info || {};
  const notices = _studioAnnouncements || [];
  const lang = _getStudioUiLang();
  const options = (opts && typeof opts === "object") ? opts : {};

  let modal = document.getElementById("studioUpdateModal");
  if (modal) modal.remove();
  modal = document.createElement("div");
  modal.id = "studioUpdateModal";
  modal.style.cssText = "position:fixed;inset:0;z-index:9999;background:rgba(10,12,18,.72);backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:16px;";

  const hasUpd = Boolean(curInfo.enabled && curInfo.has_update);
  const curVer = curInfo.current_version || _RELEASE_VERSION;
  const latVer = curInfo.latest_version || curVer;
  const isUpToDate = curInfo.enabled && !hasUpd && !curInfo.error;
  const latestBadge = isUpToDate
    ? `<span style="font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;background:rgba(16,185,129,.16);border:1px solid rgba(52,211,153,.4);color:#6ee7b7;vertical-align:middle;">✅ 已是最新</span>`
    : "";
  const headerTitle = hasUpd
    ? `🔔 发现新版本 v${_escapeSafeHtml(latVer)}`
    : `📋 版本说明与公告 · v${_escapeSafeHtml(curVer)} ${latestBadge}`;
  const subText = hasUpd
    ? `当前版本：v${_escapeSafeHtml(curVer)} → 最新版本：v${_escapeSafeHtml(latVer)}（增量更新自动保留 studio_config.json 与自建角色）`
    : !curInfo.enabled ? `当前运行版本 v${_escapeSafeHtml(curVer)} · 未启用在线更新，显示本地公告`
    : (curInfo.error
      ? `当前运行版本：v${_escapeSafeHtml(curVer)}（离线或暂未连上 GitHub：${_escapeSafeHtml(curInfo.error)}）`
      : `当前已是最新版本 v${_escapeSafeHtml(curVer)} · 仓库：${_escapeSafeHtml(curInfo.repo || "lingning0806/Anime_Prompt_Studio")}`);

  let noticesHtml = "";
  if (notices.length > 0) {
    const cards = notices.map(a => {
      const nTitle = _escapeSafeHtml(_pickLocalizedField(a, "title", lang));
      const nBody = _renderSafeMarkdown(_pickLocalizedField(a, "body", lang), lang);
      const nDate = a.date ? `<span style="font-size:11px;color:#7f92b0;">${_escapeSafeHtml(a.date)}</span>` : "";
      const lLabel = _escapeSafeHtml(_pickLocalizedField(a, "link_label", lang) || "查看详情");
      const nLink = a.link_url
        ? `<div style="margin-top:6px;"><a href="${_escapeSafeHtml(a.link_url)}" target="_blank" rel="noopener noreferrer" style="font-size:11.5px;color:#7dd3fc;text-decoration:none;">🔗 ${lLabel} →</a></div>`
        : "";
      return `
        <div style="background:rgba(99,102,241,.07);border:1px solid rgba(129,140,248,.22);border-radius:10px;padding:10px 12px;margin-bottom:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
            <div style="font-size:13px;font-weight:700;color:#e0e7ff;">📢 ${nTitle}</div>
            ${nDate}
          </div>
          <div style="font-size:12.5px;">${nBody}</div>
          ${nLink}
        </div>
      `;
    }).join("");
    noticesHtml = `<div style="margin-bottom:12px;">${cards}</div>`;
  }

  const fallbackMsg = lang === "en"
    ? "No release notes cached yet. Click **Check Updates** or visit GitHub Releases."
    : (lang === "ja"
      ? "更新履歴が未取得です。「更新確認」または GitHub Releases をご確認ください。"
      : "暂未拉取到 Release 说明，可点击右上角「检查更新」或前往 GitHub 页面查看。");
  const changelogHtml = _renderSafeMarkdown(curInfo.changelog || fallbackMsg, lang);

  modal.innerHTML = `
    <div style="width:100%;max-width:560px;background:#161922;border:1px solid rgba(255,255,255,.12);border-radius:14px;padding:20px;color:#e6edf7;box-shadow:0 20px 60px rgba(0,0,0,.55);">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px;">
        <div style="font-size:16px;font-weight:700;">${headerTitle}</div>
        <div style="display:flex;align-items:center;gap:8px;">
          <button id="updRefreshBtn" type="button" style="padding:4px 9px;border-radius:7px;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.04);color:#cbd5e1;font-size:11.5px;cursor:pointer;">🔄 检查更新</button>
          <button id="updCloseBtn" type="button" style="background:none;border:none;color:#8b9bb4;font-size:18px;cursor:pointer;line-height:1;">✕</button>
        </div>
      </div>
      <div style="font-size:12px;color:#8fa3bf;margin-bottom:12px;">${subText}</div>
      <div style="max-height:320px;overflow:auto;padding-right:2px;margin-bottom:14px;">
        ${noticesHtml}
        <div style="background:#0f1219;border:1px solid rgba(255,255,255,.07);border-radius:10px;padding:12px 14px;font-size:12.5px;">${changelogHtml}</div>
      </div>
      <div id="updStatusMsg" style="font-size:12px;color:#7dd3fc;margin-bottom:10px;display:none;"></div>
      <div style="display:flex;gap:10px;justify-content:flex-end;">
        <a href="${_escapeSafeHtml(curInfo.html_url || 'https://github.com/lingning0806/Anime_Prompt_Studio/releases/latest')}" target="_blank" rel="noopener noreferrer" style="padding:8px 14px;border-radius:8px;border:1px solid rgba(255,255,255,.15);color:#cbd5e1;text-decoration:none;font-size:12.5px;">📦 GitHub 页面</a>
        ${(hasUpd && curInfo.patch_url) ? `<button id="updApplyBtn" type="button" style="padding:8px 16px;border-radius:8px;border:none;background:linear-gradient(135deg,#38bdf8,#6366f1);color:#fff;font-weight:600;font-size:12.5px;cursor:pointer;">⚡ 一键增量更新</button>` : ""}
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  modal.onclick = (e) => { if (e.target === modal) modal.remove(); };
  document.getElementById("updCloseBtn").onclick = () => modal.remove();

  const refBtn = document.getElementById("updRefreshBtn");
  const statusEl = document.getElementById("updStatusMsg");
  if (options.manualChecked && statusEl) {
    const nowStr = new Date().toTimeString().slice(0, 8);
    if (hasUpd) {
      statusEl.style.display = "block";
      statusEl.style.color = "#7dd3fc";
      statusEl.textContent = `🔔 发现新版本 v${latVer}，可点击下方按钮进行更新（检查于 ${nowStr}）`;
      if (typeof showToast === "function") showToast(`发现新版本 v${latVer}`);
    } else if (!curInfo.enabled) {
      statusEl.style.display = "block";
      statusEl.textContent = "已刷新本地公告。在线检查需要在设置文件中配置 update_repo。";
    } else if (curInfo.error) {
      statusEl.style.display = "block";
      statusEl.style.color = "#fbbf24";
      statusEl.textContent = `⚠️ 检查更新失败：${curInfo.error}`;
      if (typeof showToast === "function") showToast("检查更新失败：" + curInfo.error);
    } else {
      statusEl.style.display = "block";
      statusEl.style.color = "#4ade80";
      statusEl.textContent = `✅ 检查完成（${nowStr}）：当前 v${curVer} 已是最新版本！`;
      if (refBtn) {
        refBtn.textContent = "✅ 已是最新";
        refBtn.style.borderColor = "rgba(52,211,153,0.5)";
        refBtn.style.background = "rgba(16,185,129,0.16)";
        refBtn.style.color = "#6ee7b7";
        setTimeout(() => {
          if (refBtn && refBtn.isConnected && !refBtn.disabled) {
            refBtn.textContent = "🔄 检查更新";
            refBtn.style.borderColor = "rgba(255,255,255,.14)";
            refBtn.style.background = "rgba(255,255,255,.04)";
            refBtn.style.color = "#cbd5e1";
          }
        }, 3000);
      }
      if (typeof showToast === "function") showToast(`当前 v${curVer} 已是最新版本`);
    }
  }
  if (refBtn) {
    refBtn.onclick = async () => {
      refBtn.disabled = true;
      refBtn.textContent = "⏳ 检查中...";
      try {
        sessionStorage.removeItem(_UPDATE_CACHE_KEY);
        const [uRes, aRes] = await Promise.all([
          fetch("/api/update/check?refresh=1", { cache: "no-store" }).then(r => r.json()).catch(() => curInfo),
          fetch("/api/announcements?refresh=1", { cache: "no-store" }).then(r => r.json()).catch(() => ({ announcements: notices })),
        ]);
        const nextNotices = Array.isArray(aRes && aRes.announcements) ? aRes.announcements : notices;
        try {
          sessionStorage.setItem(_UPDATE_CACHE_KEY, JSON.stringify({ info: uRes, announcements: nextNotices }));
        } catch (e) {}
        _renderUpdatePill(uRes, nextNotices);
        _openUpdateModal(uRes, nextNotices, { manualChecked: true });
      } catch (e) {
        refBtn.disabled = false;
        refBtn.textContent = "🔄 检查更新";
      }
    };
  }

  const applyBtn = document.getElementById("updApplyBtn");
  if (applyBtn) {
    applyBtn.onclick = async () => {
      const msg = document.getElementById("updStatusMsg");
      applyBtn.disabled = true;
      applyBtn.textContent = "⏳ 正在下载并合并补丁...";
      msg.style.display = "block";
      msg.textContent = "正在拉取增量补丁并自动备份旧文件，请稍候...";
      try {
        const res = await fetch("/api/update/apply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ patch_url: curInfo.patch_url, patch_sha256: curInfo.patch_sha256 || "" }),
        });
        const d = await res.json();
        if (!res.ok || d.error) throw new Error(d.error || "更新失败");
        msg.style.color = "#4ade80";
        msg.textContent = `✅ 更新成功！更新 ${d.updated_files.length} 个文件，合并 ${d.merged_presets.length} 个预设库。请重启当前工作台生效（已备份至 _backup）。`;
        applyBtn.textContent = "✅ 已完成（请重启）";
        sessionStorage.removeItem(_UPDATE_CACHE_KEY);
      } catch (err) {
        msg.style.color = "#f87171";
        msg.textContent = "❌ " + err.message + "（可点击左侧 GitHub 页面手动下载）";
        applyBtn.disabled = false;
        applyBtn.textContent = "⚡ 重试增量更新";
      }
    };
  }
}

function _checkStudioUpdate(forceRefresh) {
  if (!forceRefresh) {
    try {
      const cached = sessionStorage.getItem(_UPDATE_CACHE_KEY);
      if (cached) {
        const parsed = JSON.parse(cached);
        _renderUpdatePill(parsed.info || parsed, parsed.announcements || []);
        return;
      }
    } catch (e) {}
  }
  const qs = forceRefresh ? "?refresh=1" : "";
  Promise.all([
    fetch("/api/update/check" + qs, { cache: "no-store" }).then(r => r.json()).catch(() => null),
    fetch("/api/announcements" + qs, { cache: "no-store" }).then(r => r.json()).catch(() => null),
  ]).then(([upd, ann]) => {
    const info = upd || { enabled: false, current_version: _RELEASE_VERSION, has_update: false };
    const notices = (ann && Array.isArray(ann.announcements)) ? ann.announcements : [];
    try {
      sessionStorage.setItem(_UPDATE_CACHE_KEY, JSON.stringify({ info, announcements: notices }));
    } catch (e) {}
    _renderUpdatePill(info, notices);
  }).catch(() => {});
}

// ── Global Spotlight Quick Search (Ctrl+K) & AGY Shortcuts (Ctrl+\ / Esc) ──
let _agySearchCache = null;
let _agySearchLoading = false;
let _agySearchTab = "all";
let _agySearchResults = [];
let _agySearchActiveIdx = 0;

function _agyPassesFilter(isNsfw) {
  if (!STUDIO_PACK_CAPS.enablesNsfwFilter && isNsfw) return false;
  const cf = StudioStore.getContentFilter();
  if (cf === "sfw" && isNsfw) return false;
  if (cf === "nsfw" && !isNsfw) return false;
  return true;
}

async function _loadAgySearchCatalog() {
  if (_agySearchCache) return _agySearchCache;
  if (_agySearchLoading) return [];
  _agySearchLoading = true;
  const items = [
    { kind: "page", id: "home", title: "工作室总览", sub: "系统健康状态、快捷角色切换与最近出图", url: "/index.html", icon: STUDIO_NAV_SVGS.home, kw: "首页 概览 dashboard home" },
    { kind: "page", id: "workbench", title: "出图工作台", sub: "核心三栏创作台 · 装配、提示词与 ComfyUI 直出", url: "/workbench.html", icon: STUDIO_NAV_SVGS.workbench, kw: "工作台 生图 创作 workbench" },
    { kind: "page", id: "composer", title: "积木调配台", sub: "Scratch 式可视化提示词拼接与单块调权", url: "/composer.html", icon: STUDIO_NAV_SVGS.composer, kw: "积木 拼接 scratch composer" },
    { kind: "page", id: "gallery", title: "历史出图画廊", sub: "浏览成图、读取 PNG 元数据并一键送回精修", url: "/gallery.html", icon: STUDIO_NAV_SVGS.gallery, kw: "画廊 历史 成图 gallery" },
    { kind: "page", id: "characters", title: "角色预设馆", sub: "浏览与新建角色锚点、男伴与热门角色预设", url: "/assets/characters.html", icon: STUDIO_NAV_SVGS.characters, kw: "角色 人物 characters" },
    { kind: "page", id: "wardrobe", title: "服设衣柜馆", sub: "搭配套装、上装、下装、袜饰与配饰", url: "/assets/wardrobe.html", icon: STUDIO_NAV_SVGS.wardrobe, kw: "服装 衣柜 穿搭 wardrobe" },
    { kind: "page", id: "poses", title: "姿势与骨架库", sub: "挑选动作构图与 DWPose 骨架 ControlNet", url: "/assets/poses.html", icon: STUDIO_NAV_SVGS.poses, kw: "姿势 动作 骨架 pose" },
    { kind: "page", id: "styles", title: "画风与配方馆", sub: "切换笔触、光影与模型画风配方", url: "/assets/styles.html", icon: STUDIO_NAV_SVGS.styles, kw: "画风 风格 配方 style" },
  ];
  (STUDIO_PACK_CAPS.dlcPages || []).forEach(pg => {
    items.push({
      kind: "page", id: pg.id, title: pg.label, sub: "可选扩展 / DLC 页面",
      url: pg.url, icon: STUDIO_NAV_SVGS[pg.icon] || STUDIO_NAV_SVGS.dlc, kw: "dlc 扩展 " + (pg.label || ""),
    });
  });

  try {
    const [chRes, wdRes, psRes, stRes] = await Promise.all([
      fetch("/api/char_presets").then(r => r.ok ? r.json() : null).catch(() => null),
      fetch("/api/wardrobe").then(r => r.ok ? r.json() : null).catch(() => null),
      fetch("/api/poses").then(r => r.ok ? r.json() : null).catch(() => null),
      fetch("/api/styles").then(r => r.ok ? r.json() : null).catch(() => null),
    ]);
    if (chRes) {
      const seen = new Set();
      (chRes.core_characters || []).forEach(c => {
        if (!c || !c.id || seen.has(c.id)) return;
        seen.add(c.id);
        items.push({
          kind: "char", id: c.id, title: c.label || c.short_label || c.id,
          sub: (c.gender === "male" ? "男角 · " : "") + (c.tags || c.desc || "核心角色"),
          thumb: c.preview || "", nsfw: !!c.nsfw, kw: (c.id + " " + (c.tags || "")),
        });
      });
      ((chRes.lib && chRes.lib.categories) || []).forEach(cat => {
        const catNsfw = !!cat.nsfw;
        (cat.items || []).forEach(c => {
          if (!c || !c.id || seen.has(c.id)) return;
          seen.add(c.id);
          items.push({
            kind: "char", id: c.id, title: c.name || c.label || c.id,
            sub: _cleanDisplayCatName(cat.name || "角色预设") + " · " + (c.tags || ""),
            thumb: c.preview || "", nsfw: catNsfw || !!c.nsfw,
            kw: (c.id + " " + (cat.name || "") + " " + (c.tags || "")),
          });
        });
      });
    }
    if (wdRes && Array.isArray(wdRes.categories)) {
      wdRes.categories.forEach(cat => {
        const catNsfw = !!cat.nsfw;
        (cat.items || []).forEach(it => {
          if (!it || !it.id) return;
          items.push({
            kind: "wardrobe", id: it.id, catId: cat.id, catMulti: !!cat.multi,
            title: it.name || it.id, sub: _cleanDisplayCatName(cat.name || "服设") + " · " + (it.tags || ""),
            tags: it.tags || "", thumb: it.preview || "", nsfw: catNsfw || !!it.nsfw,
            kw: (it.id + " " + (cat.name || "") + " " + (it.tags || "")),
          });
        });
      });
    }
    if (psRes && Array.isArray(psRes.categories)) {
      psRes.categories.forEach(cat => {
        const catNsfw = !!cat.nsfw;
        (cat.items || []).forEach(it => {
          if (!it || !it.id) return;
          items.push({
            kind: "pose", id: it.id, catId: cat.id, catMulti: !!cat.multi,
            title: it.name || it.id, sub: _cleanDisplayCatName(cat.name || "姿势") + " · " + (it.tags || ""),
            tags: it.tags || "", skeleton_file: it.skeleton_file || "",
            thumb: it.preview || "", nsfw: catNsfw || !!it.nsfw,
            kw: (it.id + " " + (cat.name || "") + " " + (it.tags || "")),
          });
        });
      });
    }
    if (stRes && Array.isArray(stRes.styles)) {
      stRes.styles.forEach(s => {
        if (!s || !s.id) return;
        items.push({
          kind: "style", id: s.id, title: s.name || s.id,
          sub: s.use_case || s.tags || "画风配方",
          tags: s.tags || "", thumb: s.preview || "", nsfw: !!s.nsfw,
          kw: (s.id + " " + (s.use_case || "") + " " + (s.tags || "")),
        });
      });
    }
  } catch {}
  _agySearchCache = items;
  _agySearchLoading = false;
  return items;
}

function _ensureGlobalSearchModal() {
  let modal = document.getElementById("agySearchModal");
  if (modal) return modal;
  modal = document.createElement("div");
  modal.id = "agySearchModal";
  modal.className = "agy-search-backdrop";
  modal.onclick = (e) => { if (e.target === modal) closeGlobalSearch(); };
  modal.innerHTML = `
    <div class="agy-search-card" role="dialog" aria-modal="true" aria-label="全局快搜">
      <div class="agy-search-head">
        ${_AGY_SVGS.search}
        <input type="text" id="agySearchInput" class="agy-search-input" placeholder="搜索页面、角色、服装、姿势、画风（支持中英文词条）..." autocomplete="off" />
        <button type="button" class="agy-btn" onclick="closeGlobalSearch()" title="关闭 (Esc)" style="width:28px;height:28px;font-size:14px;">✕</button>
      </div>
      <div class="agy-search-tabs" id="agySearchTabs">
        <button type="button" class="agy-search-tab active" data-tab="all" onclick="_setAgySearchTab('all')">全部</button>
        <button type="button" class="agy-search-tab" data-tab="page" onclick="_setAgySearchTab('page')">页面</button>
        <button type="button" class="agy-search-tab" data-tab="char" onclick="_setAgySearchTab('char')">角色</button>
        <button type="button" class="agy-search-tab" data-tab="wardrobe" onclick="_setAgySearchTab('wardrobe')">服设</button>
        <button type="button" class="agy-search-tab" data-tab="pose" onclick="_setAgySearchTab('pose')">姿势</button>
        <button type="button" class="agy-search-tab" data-tab="style" onclick="_setAgySearchTab('style')">画风</button>
      </div>
      <div class="agy-search-list" id="agySearchList">
        <div style="padding:18px;text-align:center;color:#7e90ae;font-size:12.5px;">正在加载资产索引...</div>
      </div>
      <div class="agy-search-foot">
        <span>点击页面直接跳转 · 点击资产直接装配并前往工作台</span>
        <span>↑↓ 选择 · Enter 确认 · Esc 关闭</span>
      </div>
    </div>`;
  document.body.appendChild(modal);
  const inp = document.getElementById("agySearchInput");
  inp.addEventListener("input", () => _renderAgySearchResults());
  inp.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (_agySearchResults.length) {
        _agySearchActiveIdx = (_agySearchActiveIdx + 1) % _agySearchResults.length;
        _highlightAgySearchItem();
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (_agySearchResults.length) {
        _agySearchActiveIdx = (_agySearchActiveIdx - 1 + _agySearchResults.length) % _agySearchResults.length;
        _highlightAgySearchItem();
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (_agySearchResults[_agySearchActiveIdx]) _activateAgySearchItem(_agySearchResults[_agySearchActiveIdx]);
    }
  });
  return modal;
}

function _setAgySearchTab(tab) {
  _agySearchTab = tab || "all";
  document.querySelectorAll("#agySearchTabs .agy-search-tab").forEach(b => {
    b.classList.toggle("active", b.dataset.tab === _agySearchTab);
  });
  _renderAgySearchResults();
}

function _highlightAgySearchItem() {
  const list = document.getElementById("agySearchList");
  if (!list) return;
  const btns = list.querySelectorAll(".agy-search-item");
  btns.forEach((b, i) => {
    b.classList.toggle("active", i === _agySearchActiveIdx);
    if (i === _agySearchActiveIdx) b.scrollIntoView({ block: "nearest" });
  });
}

function _renderAgySearchResults() {
  const list = document.getElementById("agySearchList");
  const inp = document.getElementById("agySearchInput");
  if (!list || !inp) return;
  const q = (inp.value || "").trim().toLowerCase();
  const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
  const all = (_agySearchCache || []).filter(it => {
    if (it.kind !== "page" && !_agyPassesFilter(!!it.nsfw)) return false;
    if (_agySearchTab !== "all" && it.kind !== _agySearchTab) return false;
    if (!tokens.length) return true;
    const hay = ((it.title || "") + " " + (it.sub || "") + " " + (it.kw || "")).toLowerCase();
    return tokens.every(t => hay.includes(t));
  });
  const limit = q ? 36 : (_agySearchTab === "all" ? 16 : 28);
  _agySearchResults = all.slice(0, limit);
  _agySearchActiveIdx = 0;

  if (!_agySearchResults.length) {
    list.innerHTML = `<div style="padding:22px;text-align:center;color:#7e90ae;font-size:12.5px;">未找到匹配项，试试切换分类或换个关键词</div>`;
    return;
  }
  const kindMeta = {
    page: { tag: "页面", icon: STUDIO_NAV_SVGS.home },
    char: { tag: "角色", icon: STUDIO_NAV_SVGS.characters },
    wardrobe: { tag: "服设", icon: STUDIO_NAV_SVGS.wardrobe },
    pose: { tag: "姿势", icon: STUDIO_NAV_SVGS.poses },
    style: { tag: "画风", icon: STUDIO_NAV_SVGS.styles },
  };
  list.innerHTML = _agySearchResults.map((it, idx) => {
    const km = kindMeta[it.kind] || kindMeta.page;
    const thumbHtml = it.thumb
      ? `<img class="agy-search-thumb" src="${escapeHtml(it.thumb)}" loading="lazy" alt="" />`
      : `<span class="agy-search-thumb">${it.icon || km.icon}</span>`;
    return `
      <button type="button" class="agy-search-item ${idx === 0 ? "active" : ""}" data-sidx="${idx}">
        ${thumbHtml}
        <span class="agy-search-meta">
          <div class="agy-search-title">${escapeHtml(it.title)}</div>
          <div class="agy-search-sub">${escapeHtml(it.sub || "")}</div>
        </span>
        <span class="agy-search-tag">${km.tag}</span>
      </button>`;
  }).join("");
  list.querySelectorAll(".agy-search-item").forEach(btn => {
    btn.onclick = () => {
      const idx = parseInt(btn.dataset.sidx, 10);
      if (_agySearchResults[idx]) _activateAgySearchItem(_agySearchResults[idx]);
    };
    btn.onmouseenter = () => {
      _agySearchActiveIdx = parseInt(btn.dataset.sidx, 10) || 0;
      _highlightAgySearchItem();
    };
  });
}

function _activateAgySearchItem(it) {
  closeGlobalSearch();
  if (!it) return;
  if (it.kind === "page") {
    location.href = it.url;
    return;
  }
  const onWorkbench = location.pathname.indexOf("workbench") >= 0;
  if (it.kind === "char") {
    const st = StudioStore.get();
    const cleanW = { ...(st.selectedWardrobe || {}) };
    let clearedExclusive = false;
    Object.keys(cleanW).forEach(k => {
      const w = cleanW[k];
      if (w && /专属/.test(String(w.catId || "") + " " + String(w.name || ""))) {
        delete cleanW[k];
        clearedExclusive = true;
      }
    });
    if (clearedExclusive) StudioStore.set({ selectedWardrobe: cleanW });
    if (onWorkbench && typeof window.setChar === "function") {
      if ((st.personMode || "solo") !== "solo" && typeof window.setPersonMode === "function") {
        window.setPersonMode("solo");
      }
      Promise.resolve(window.setChar(it.id)).then(() => {
        if (typeof window.instantAssemble === "function") window.instantAssemble();
      });
      showToast("已切换单人角色：" + it.title);
    } else {
      StudioStore.set({ charMode: it.id, personMode: "solo", secondCharMode: "" });
      showToast("已装配角色「" + it.title + "」，正在前往工作台...");
      setTimeout(() => { location.href = "/workbench.html"; }, 180);
    }
    return;
  }
  if (it.kind === "wardrobe") {
    const st = StudioStore.get();
    const sel = { ...(st.selectedWardrobe || {}) };
    if (!it.catMulti) {
      Object.keys(sel).forEach(k => { if (sel[k] && sel[k].catId === it.catId) delete sel[k]; });
    }
    sel[it.id] = { catId: it.catId, name: it.title, tags: it.tags || "" };
    StudioStore.set({ selectedWardrobe: sel });
    if (onWorkbench && typeof window.renderLoadoutStrip === "function") {
      window.renderLoadoutStrip();
      if (typeof window.instantAssemble === "function") window.instantAssemble();
      showToast("已装配服设：" + it.title);
    } else {
      StudioStore.autoSyncPrompt({ swapClothes: true }).finally(() => {
        location.href = "/workbench.html";
      });
      showToast("已装配服设「" + it.title + "」，正在前往工作台...");
    }
    return;
  }
  if (it.kind === "pose") {
    const st = StudioStore.get();
    const sel = { ...(st.selectedPoses || {}) };
    if (!it.catMulti) {
      Object.keys(sel).forEach(k => { if (sel[k] && sel[k].catId === it.catId) delete sel[k]; });
    }
    sel[it.id] = { catId: it.catId, name: it.title, tags: it.tags || "", skeleton_file: it.skeleton_file || "" };
    StudioStore.set({ selectedPoses: sel, usePoseCn: it.skeleton_file ? true : st.usePoseCn });
    if (onWorkbench && typeof window.renderLoadoutStrip === "function") {
      window.renderLoadoutStrip();
      if (typeof window.instantAssemble === "function") window.instantAssemble();
      showToast("已装配姿势：" + it.title);
    } else {
      showToast("已装配姿势「" + it.title + "」，正在前往工作台...");
      setTimeout(() => { location.href = "/workbench.html"; }, 180);
    }
    return;
  }
  if (it.kind === "style") {
    StudioStore.set({ selectedStyleId: it.id, selectedStyleName: it.title, selectedStyleTags: it.tags || "" });
    if (onWorkbench && typeof window.renderLoadoutStrip === "function") {
      window.renderLoadoutStrip();
      if (typeof window.instantAssemble === "function") window.instantAssemble();
      showToast("已切换画风：" + it.title);
    } else {
      StudioStore.autoSyncPrompt({ swapClothes: false }).finally(() => {
        location.href = "/workbench.html";
      });
      showToast("已切换画风「" + it.title + "」，正在前往工作台...");
    }
  }
}

async function openGlobalSearch() {
  const modal = _ensureGlobalSearchModal();
  modal.classList.add("open");
  const inp = document.getElementById("agySearchInput");
  if (inp) { inp.value = ""; inp.focus(); }
  _setAgySearchTab("all");
  await _loadAgySearchCatalog();
  _renderAgySearchResults();
}

function closeGlobalSearch() {
  const modal = document.getElementById("agySearchModal");
  if (modal) modal.classList.remove("open");
}

let _mobileRemoteActiveUrl = "";

function _setMobileQrTarget(url) {
  const cleanUrl = String(url || "").trim();
  if (!cleanUrl) return;
  _mobileRemoteActiveUrl = cleanUrl;
  const img = document.getElementById("agyMobileQrImg");
  if (img) img.src = "/api/qr.svg?text=" + encodeURIComponent(cleanUrl) + "&_t=" + Date.now();
  const readout = document.getElementById("agyMobileQrUrlText");
  if (readout) readout.textContent = cleanUrl;
  const customInp = document.getElementById("agyMobileCustomUrl");
  if (customInp && document.activeElement !== customInp) customInp.value = cleanUrl;
  document.querySelectorAll("#agyMobileIpPills .agy-qr-ip-pill").forEach((el) => {
    el.classList.toggle("active", el.dataset.url === cleanUrl);
  });
}

function _applyCustomMobileQrUrl() {
  const inp = document.getElementById("agyMobileCustomUrl");
  if (!inp) return;
  let val = inp.value.trim();
  if (!val) return;
  if (!/^https?:\/\//i.test(val)) {
    if (val.includes(":")) val = "http://" + val;
    else {
      const port = (document.getElementById("agyMobileRemoteModal")?.dataset?.port) || "8199";
      val = `http://${val}:${port}/mobile.html`;
    }
  }
  if (!/\/mobile\.html(?:$|[?#])/i.test(val) && /^https?:\/\/[^/]+\/?$/i.test(val)) {
    val = val.replace(/\/+$/, "") + "/mobile.html";
  }
  inp.value = val;
  _setMobileQrTarget(val);
}

async function _refreshMobileRemoteInfo() {
  const statusEl = document.getElementById("agyMobileLanStatus");
  const hintEl = document.getElementById("agyMobileLanHint");
  const pillsEl = document.getElementById("agyMobileIpPills");
  const modal = document.getElementById("agyMobileRemoteModal");
  if (statusEl) {
    statusEl.className = "agy-qr-status";
    statusEl.textContent = "正在检测局域网地址与监听状态...";
  }
  try {
    const res = await fetch("/api/lan_info", { cache: "no-store" });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || "检测失败");
    if (modal) modal.dataset.port = String(d.port || 8199);

    if (statusEl) {
      if (d.lan_enabled) {
        statusEl.className = "agy-qr-status ok";
        statusEl.textContent = `✅ 局域网监听中 (${d.bind_host}:${d.port}) · 同一 Wi-Fi / 私有内网可直连`;
      } else {
        statusEl.className = "agy-qr-status warn";
        statusEl.textContent = `⚠️ 当前仅监听本机 (${d.bind_host}:${d.port})，手机暂时无法连入`;
      }
    }
    if (hintEl) {
      if (d.lan_enabled) {
        hintEl.style.display = "none";
      } else {
        hintEl.style.display = "block";
        hintEl.innerHTML = `请在启动命令加上 <code>--host 0.0.0.0</code>（或运行 <code>一键启动_浏览器版.bat</code>）重启星映，并确保 Windows 防火墙放行 TCP <code>${escapeHtml(String(d.port || 8199))}</code> 入站。`;
      }
    }
    const ips = Array.isArray(d.ips) ? d.ips : [];
    if (pillsEl) {
      if (ips.length) {
        pillsEl.innerHTML = ips.map((item) => `
          <button type="button" class="agy-qr-ip-pill" data-url="${escapeHtml(item.url)}" onclick="_setMobileQrTarget(this.dataset.url)">
            <span class="k">${escapeHtml(item.label)}</span>
            <b>${escapeHtml(item.ip)}</b>
          </button>
        `).join("");
      } else {
        pillsEl.innerHTML = `<span style="font-size:12px;color:#94a3b8;">未检测到可用局域网 IP，可使用下方本机或自定义链接。</span>`;
      }
    }
    const targetUrl = d.primary_url || d.local_url || `${location.origin}/mobile.html`;
    _setMobileQrTarget(targetUrl);
  } catch (e) {
    if (statusEl) {
      statusEl.className = "agy-qr-status warn";
      statusEl.textContent = "检测局域网信息失败：" + e.message;
    }
    _setMobileQrTarget(`${location.origin}/mobile.html`);
  }
}

function _ensureMobileRemoteModal() {
  let modal = document.getElementById("agyMobileRemoteModal");
  if (modal) return modal;
  modal = document.createElement("div");
  modal.id = "agyMobileRemoteModal";
  modal.className = "agy-qr-backdrop";
  modal.onclick = (e) => {
    if (e.target === modal) closeMobileRemoteModal();
  };
  modal.innerHTML = `
    <div class="agy-qr-card" onclick="event.stopPropagation()">
      <div class="agy-qr-head">
        <div>
          <div class="agy-qr-title">📱 手机远程遥控<span class="agy-qr-wip-badge">测试中 · 暂时不可用</span></div>
          <div class="agy-qr-sub">跨设备手机遥控功能仍在内测适配阶段</div>
        </div>
        <button type="button" class="agy-btn" onclick="closeMobileRemoteModal()" aria-label="关闭">✕</button>
      </div>
      <div class="agy-qr-wip-box" id="agyMobileWipNotice">
        <div class="wip-h">🚧 当前状态：测试中，暂时不可用</div>
        <div>手机端局域网扫码连接功能仍在跨设备适配与排查中（部分路由器隔离、iOS Safari 与代理 TUN 环境可能无法连通）。当前暂不开放正式使用，请等待后续版本恢复。</div>
      </div>
      <div class="agy-qr-actions">
        <button type="button" class="btn btn-primary btn-sm" onclick="closeMobileRemoteModal()">知道了</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  return modal;
}

function openMobileRemoteModal() {
  if (window.StudioUiScale && typeof window.StudioUiScale.closePopover === "function") {
    window.StudioUiScale.closePopover();
  }
  const modal = _ensureMobileRemoteModal();
  modal.classList.add("open");
}

function closeMobileRemoteModal() {
  const modal = document.getElementById("agyMobileRemoteModal");
  if (modal) modal.classList.remove("open");
}

(function initAgyGlobalShortcuts() {
  if (typeof window === "undefined") return;
  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.code === "KeyK" || e.key === "k" || e.key === "K")) {
      e.preventDefault();
      const m = document.getElementById("agySearchModal");
      if (m && m.classList.contains("open")) closeGlobalSearch();
      else openGlobalSearch();
    } else if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.code === "Backslash" || e.key === "\\")) {
      e.preventDefault();
      toggleStudioSidebar();
    } else if (e.key === "Escape") {
      if (window.StudioUiScale && typeof window.StudioUiScale.closePopover === "function") {
        window.StudioUiScale.closePopover();
      }
      const qm = document.getElementById("agyMobileRemoteModal");
      if (qm && qm.classList.contains("open")) {
        closeMobileRemoteModal();
        return;
      }
      const m = document.getElementById("agySearchModal");
      if (m && m.classList.contains("open")) {
        closeGlobalSearch();
      } else if ((document.body.classList.contains("sidebar-overlay") || window.innerWidth <= 1180) && document.body.classList.contains("sidebar-open")) {
        toggleStudioSidebar(false);
      }
    }
  });
})();


// ── Public-Safe Frosted Glass & Boss Key (Alt+B) Privacy Blur Toggle ──
(function initPrivacyBossKey() {
  const apply = () => {
    const allBlur = localStorage.getItem('studio_blur_all') === '1';
    document.documentElement.classList.toggle('blur-all-media', allBlur);
  };
  apply();
  window.addEventListener('keydown', (e) => {
    if (e.altKey && (e.code === 'KeyB' || e.key === 'b' || e.key === 'B')) {
      e.preventDefault();
      const next = localStorage.getItem('studio_blur_all') === '1' ? '0' : '1';
      localStorage.setItem('studio_blur_all', next);
      apply();
    }
  });
})();
