"""The four v7 scripts. Authored text is checked against design/residents in tests."""
from typing import TypedDict
import random

from .topics import TOPICS


class ResidentScript(TypedDict):
    key: str
    name: str
    place: str
    gesture: str
    prompt: str
    lines: dict[str, str]
    rounds: list[dict]
    cards: dict[str, dict[str, str]]
    stamp: dict
    relay: dict
    topics: list[dict]


RING = ["gull", "wind", "taoist", "brewer"]

_LINES = {
    "gull": {
        "hello": "嘘，我是栈桥的阿白！认准我头顶这撮蓝毛！",
        "pair": "嘿，两位！我是阿白，欢迎来栈桥做客！",
        "trio": "哇，三个人！栈桥今天真热闹！",
        "intro": "我家就在栈桥尽头，那座金顶小亭子下面。来，我带你们逛逛！",
        "from.brewer": "小酿酒师让你来的吧？它们酒标上那座亭子，就是我家！",
        "from.wind": "呼，是那阵红风把你吹到栈桥来的吧？",
        "from.taoist": "道士又托你来看我啦？它上回说要来，结果睡过头了！",
        "r1.ask": "要是跟我去栈桥野餐，你会带啥好吃的？",
        "r1.fact": "告诉你个秘密：在栈桥，我们海鸥最爱的就是油条！",
        "talk_seafood": "这么鲜呀！我把栈桥最靠海的位子留给你。",
        "talk_fruit": "水果归你，海景归咱俩！哦，还有一根油条，归我。",
        "talk_grill": "哎哟，这香味儿，海风隔着半条栈桥都闻得见！",
        "talk_sweet": "甜的呀！你慢慢吃，我把翅膀借你挡挡太阳。",
        "talk_drink": "杯子可得拿稳啦，栈桥的海风最爱掀盖子！",
        "talk_nothing": "空着手也行呀，正好腾出两只手，跟我一起学飞！",
        "talk_food": "被你猜中啦！油条掰成小块，往天上一抛，我们就来接！",
        "talk_group": "都带上，都带上！咱们铺块野餐布，坐成一圈吹海风。",
        "r2.ask": "考考你：青岛这个名字，是从哪儿来的？",
        "r2.right": "哇，你答对啦！比我还像栈桥老住户！",
        "r2.near": "有点意思！再往海里想一想？",
        "r2.fact": "栈桥东边那座小青岛，原来就叫“青岛”，这座城就是跟它起的名！",
        "r2.fact2": "它长得像一把琴，晚上岛上的灯塔还会一闪一闪呢！",
        "r3.ask": "你想看栈桥冬天满天的红嘴鸥，还是夏天浪花里的回澜阁？",
        "r3.winter": "冬天好！那可是我们海鸥的主场！",
        "r3.summer": "夏天海水暖，可我最热闹的时候，在冬天哦！",
        "r3.fact": "每年冬天，我的亲戚们从西伯利亚飞几千公里，来栈桥过冬。",
        "r3.fact2": "从 1994 年冬天起，栈桥就有人喂我们，来过冬的伙伴一年比一年多！",
        "r3.extra": "栈桥有 130 多年啦，我家那座回澜阁，是 90 多年前加盖的。",
        "action.story": "在栈桥，大家把油条托在手心、举高高，我们就从天上俯冲下来接！",
        "action": "来，张开手，托好这根油条！",
        "reward": "咻！接住啦！这一口，香！",
        "encore": "这片栈桥飞羽送给你，替我陪你去看海。",
        "action.miss": "没关系，我自己表演一个空中接油条！",
        "invite": "来张合影吧！有一位朋友在脸旁比耶，保持三秒就行！",
        "refer.wind": "顺着海边一直往东飞，有一阵红色的风。再敲两下门，去找五月的风吧！",
        "refer.brewer": "登州路的小酿酒师，酒标上画的就是我家。再敲敲门，替我问声好！",
        "refer.taoist": "崂山上住着一位爱打盹的海豹道士。再敲门，记得大点声叫醒它！",
        "goodbye": "下次来栈桥，记得抬头找我呀！",
        "finale": "四位都见过啦！拿着这四张票，从栈桥出发，把青岛走一遍吧！",
        "ack.happy.0": "嘿，乐得我都想翻个跟头啦！",
        "ack.happy.1": "这份开心，分我一小口呀！",
        "ack.question.0": "咦，你把阿白也问好奇啦！",
        "ack.sad.0": "来，借你一边翅膀，靠一靠。",
        "ack.unclear.0": "哎呀，风太大，阿白没听清。",
        "ack.other.0": "嘘，我把这句话藏进羽毛里啦。"
    },
    "wind": {
        "hello": "呼——我从五四广场吹过来啦！我是五月的风！",
        "pair": "两位，抓稳啦！五月的风来接你们啦！",
        "trio": "三位旅客，五月的风要出发啦！",
        "intro": "五四广场上那座红红的、转着圈的大雕塑，就是我。今天我当你的导游！",
        "from.gull": "阿白托我来接你？它肯定又抱着油条，飞不动啦！",
        "from.brewer": "闻到麦芽香了！是小酿酒师让你来找我的吧？",
        "from.taoist": "道士醒啦？它说要请我吹散山上的云呢！",
        "r1.ask": "我从五四广场出发，这趟想让我吹你去青岛哪一站？",
        "r1.fact": "想去海边的话，坐地铁到五四广场站，出来就能看见我和大海！",
        "talk_pier": "去栈桥！我先绕回澜阁飞一圈，帮你把海鸥请进画面。",
        "talk_laoshan": "去崂山呀，我把山顶的云吹开，一眼就能看到海。",
        "talk_square": "就去五四广场！顺着海边走，最红的那一抹，就是我啦。",
        "talk_sun": "那咱们找个能看海的坡，等太阳把浪尖染成橘子色。",
        "talk_fish": "站高一点吧，红屋顶一层一层的，刚好够我跳过去。",
        "talk_eat": "跟着香味走呀，我最会把小巷里的饭香吹到街口。",
        "talk_home": "回家的路，我陪你吹一段，口袋里再装点青岛的海风。",
        "talk_free": "那就沿海边慢慢走。走到哪片浪花好看，咱们就在哪儿停。",
        "talk_group": "好，一站一站来！谁也不用落下，风能把你们连成一条旅行线。",
        "r2.ask": "猜猜看，我为什么是红色的，还偏偏叫“五月的风”？",
        "r2.right": "你知道！那我就不卖关子，讲给大家听。",
        "r2.guess": "有想象力！不过答案藏在 100 多年前。",
        "r2.fact": "1919 年 5 月，青岛的命运牵动了全中国，五四运动就这样开始了。",
        "r2.fact2": "所以我是中国红，一圈圈往上转，像一阵往上冲的风。",
        "r2.extra": "我有 30 米高，500 多吨重，是全国最大的钢做的城市雕塑！",
        "r3.ask": "我带你去奥帆中心看海，还是去八大关看老房子？",
        "r3.sea": "看海！那我得带你去我的邻居家。",
        "r3.house": "老房子！那就往西吹，去八大关。",
        "r3.fact.sea": "我东边就是奥帆中心，奥运会的帆船比赛，就在这片海上比过！",
        "r3.fact.house": "八大关的路都用古代关口起名，一路走过去，像逛一场万国建筑展。",
        "action.story": "帆船出海，全靠借风。我们一起起一阵风吧！",
        "action": "朝我挥挥手，再把手掌停在风里。",
        "reward": "起风啦！看，整座城都亮了！",
        "encore": "把青岛的晚霞，折进这张五月风笺，送给你。",
        "action.miss": "没关系，我自己转一圈，风就来啦！",
        "invite": "跟风合个影吧！一位朋友在脸边比耶，保持三秒就好。",
        "refer.taoist": "再往东吹，就到崂山啦。山上的海豹道士，正等着人叫醒呢。再敲两下门吧！",
        "refer.gull": "往西吹到栈桥，有只抱油条的海鸥。再敲敲门，去找阿白吧！",
        "refer.brewer": "闻，城里飘来一股麦芽香！再敲门，去登州路找小酿酒师吧。",
        "goodbye": "记得来五四广场，我一吹风，你就认得我啦。",
        "finale": "四位都见过啦！四张票连成一条线，青岛就让风陪你走完！",
        "ack.happy.0": "呼——我也想跟着你转圈啦！",
        "ack.happy.1": "抓稳啦，带着这份欢喜出发！",
        "ack.question.0": "咦，这一问，我都忘了转圈啦！",
        "ack.sad.0": "我轻轻吹，陪你慢慢走。",
        "ack.unclear.0": "呼，转晕啦，没听明白。",
        "ack.other.0": "好呀，让我陪你吹一会儿风。"
    },
    "taoist": {
        "hello": "这声敲门，把贫道的午觉都敲醒了。有礼了。",
        "pair": "两位有缘人，来得正好。",
        "trio": "三位都来了，贫道就不打盹了。",
        "intro": "贫道住在崂山海边，一块晒得暖暖的大石头上。山和海，都是邻居。",
        "from.wind": "原来是那阵红风把你吹上山的。难怪山门口的云都散了。",
        "from.gull": "阿白又说贫道睡过头了吧？咳，这回醒着呢。",
        "from.brewer": "山下小酿酒师的客人？好，先喝口崂山的泉水，润润嗓子。",
        "r1.ask": "崂山的云签，贫道替你捎个愿。想给谁求个什么福？",
        "r1.fact": "贫道不算命，只送祝福。愿望嘛，还得靠你自己一步一步去走。",
        "r1.fact2": "说起来，贫道的亲戚斑海豹，可是国家一级保护动物哟。",
        "talk_exam": "贫道送你一缕崂山的清风，愿你落笔时，想得起每一个答案。",
        "talk_money": "金山银山，贫道搬不动。送你一签，愿你付出的都有回报。",
        "talk_win": "这签就送给整个队伍吧。愿你们一开口，台下就响起掌声。",
        "talk_health": "平安二字，最是珍贵。愿你牵挂的人，日日都好。",
        "talk_work": "愿你敲的下一扇门，正好有人等你来。",
        "talk_love": "那就借崂山的月光，给两个人照一条相遇的路。",
        "talk_joy": "把烦恼搁在山门口吧。贫道一甩袖子，让云带它走。",
        "talk_cute": "贫道圆一些，打起坐来，才稳当嘛。",
        "talk_group": "愿望虽不同，云签倒能写在一处。愿你们都如意。",
        "r2.ask": "你听说过崂山道士学穿墙的故事吗？",
        "r2.yes": "听过呀！那你肯定记得，他最后撞了个大包。",
        "r2.no": "没听过？那贫道给你讲讲。",
        "r2.fact": "从前有个王生，上崂山学道，嫌砍柴太苦，只想学穿墙术。",
        "r2.fact2": "回家一显摆，口诀不灵，砰！一头撞在墙上。",
        "r2.moral": "这故事写在《聊斋志异》里。本事要踏实学，可不能光想着显摆哟。",
        "r3.ask": "崂山最高的巨峰，你猜有多高？",
        "r3.close": "好眼力，就差一点点！",
        "r3.low": "再往高了猜，崂山可不矮。",
        "r3.high": "哎哟，那可要顶到天上去喽。",
        "r3.fact": "1132 米多！山在海边，海在山脚，这才稀奇。",
        "r3.fact2": "老话说“泰山虽云高，不如东海崂”。",
        "r3.extra": "山下太清宫一带，还种出了北方少见的崂山绿茶，喝一口，有海雾的味道。",
        "r3.extra2": "爬山渴了，来瓶崂山可乐。啥味道？贫道说不清，你自己尝尝！",
        "action.story": "《崂山道士》里的王生学穿墙，撞了个大包。咱们试试，口诀贫道来念！",
        "action": "伸出手掌，向前一推，定！",
        "reward": "哎？穿过来的，怎么是贫道的午饭？",
        "encore": "再来！这回，崂山云签穿过来啦！",
        "action.miss": "莫急，莫急。贫道先穿给你看。哎哟！还好是云做的墙。",
        "invite": "相逢是缘，合个影吧。一位朋友在脸旁比耶，停三秒便好。",
        "refer.brewer": "下山回城，登州路有位小酿酒师，最会讲老厂房的故事。再敲两下门吧。",
        "refer.gull": "栈桥的阿白，总说贫道爱睡懒觉。你去替贫道说句公道话？再敲门吧。",
        "refer.wind": "山下五四广场有一阵红风，跑得比贫道快多了。再敲门，它就来。",
        "goodbye": "山门常开，咱们后会有期。",
        "finale": "四位都见过了，缘分圆满。拿着这四张票，把青岛慢慢走一遍吧。",
        "ack.happy.0": "妙哉，贫道也跟着欢喜。",
        "ack.happy.1": "善哉，且把这份欢喜收好。",
        "ack.question.0": "这一问，倒把贫道问醒了。",
        "ack.sad.0": "莫急，且靠着贫道歇一歇。",
        "ack.unclear.0": "惭愧，贫道方才打了个盹。",
        "ack.other.0": "嗯，容贫道慢慢品一品。"
    },
    "brewer": {
        "hello": "哟，门敲得这么响！我是登州路的啤酒小人，快进来坐！",
        "pair": "两位来得巧！我这锅麦芽刚煮好，快进来坐！",
        "trio": "三位，挤一挤，咱们刚好凑一桌！",
        "intro": "我住的这间老厂房，120 多岁啦。走，我带你们转转！",
        "from.gull": "阿白让你来的吧？它住的栈桥啊，就画在我们的酒标上！",
        "from.wind": "风把你吹来的吧？难怪一进门，就带着一股海味儿！",
        "from.taoist": "老道士又在山上打盹，倒把客人送下山来啦！",
        "r1.ask": "听过青岛人说“吃嘎啦”吗？你是头一回来青岛吗？",
        "r1.first": "欢迎欢迎！那我先教你一句青岛话。",
        "r1.back": "老朋友回来啦！那这句青岛话，你肯定会。",
        "r1.fact": "在青岛，喝叫“哈”，蛤蜊叫“嘎啦”。哈啤酒，吃嘎啦，这就是青岛的夏天！",
        "r1.fact2": "想吃嘎啦，学本地人：菜市场挑新鲜的，找加工店现炒！",
        "r2.ask": "登州路这间青啤老厂房，你猜有多少岁了？",
        "r2.close": "好眼力！差不多就是这个数。",
        "r2.low": "再往大了猜！它可比你想的老多啦。",
        "r2.high": "哪有那么老，我的泡沫都要笑出来啦！",
        "r2.fact": "这里从 1903 年就开始酿啤酒，到今天 120 多年啦！",
        "r2.fact2": "才开厂三年，这里酿的酒就漂洋过海拿了金奖！",
        "r2.extra": "厂里还有台 1896 年的老电机，一直转到 1995 年才退休！",
        "r3.ask": "要是坐在金沙滩啤酒节的长桌边，这杯麦芽汽水你想敬谁？",
        "r3.fact": "青岛人爱用塑料袋打散啤，拎着就回家。夏天来，还能赶上啤酒节！",
        "r3.fact2": "啤酒节从 1991 年办到现在，是青岛夏天最热闹的时候！",
        "talk_family": "给家里人那杯，添一点甜。辛苦的话，今天咱们替他们说。",
        "talk_team": "敬一起熬过夜的伙伴！这一杯，少点苦，多点甜。",
        "talk_love": "那我偷偷画两颗心，藏在这杯的泡沫里。",
        "talk_friend": "敬朋友！咱把杯子碰响点，让想念的人也听见。",
        "talk_teacher": "敬老师！这一杯麦芽香里，藏着一声谢谢。",
        "talk_all": "好，杯子都举高点！这一声碰杯，送给在场的每一个人。",
        "talk_birthday": "生日快乐呀！我把泡沫堆高点，给你当个小蛋糕。",
        "talk_alcohol": "放心吧，我给你留的是麦芽汽水，咕嘟咕嘟，一点酒都没有。",
        "talk_me": "敬我呀？嘿，我的泡沫都要高兴得冒出来了！",
        "talk_place": "敬青岛！把红瓦、海风，还有咱这次碰面，都装进杯里。",
        "talk_group": "好，杯子挨近点！你们每个人的那一份，我都给满上。",
        "action.story": "青岛人见了面，先碰一杯，说声“碰一个”，就算交上朋友啦。",
        "action": "来，握个拳，跟我碰一杯！",
        "reward": "叮！碰上啦！瞧这一串金色的泡泡！",
        "encore": "趁泡泡还没散，送你一枚麦浪金章。",
        "action.miss": "没碰上也不要紧，我自己跟自己碰一个，叮！",
        "invite": "一起来张合影吧！一位朋友在脸旁比耶，保持三秒就成！",
        "refer.gull": "青岛啤酒的酒标上，画的就是栈桥回澜阁。住在那儿的阿白，你去敲门问问它！",
        "refer.wind": "想看海边最红的那阵风？再敲两下门，五月的风就来啦。",
        "refer.taoist": "山上那位海豹道士，最会讲崂山的故事。再敲敲门试试！",
        "goodbye": "下回再来，我给你留着靠窗那张桌！",
        "finale": "四位住客都见过啦！你手里这四张票，连起来就是一条青岛路线。来，碰一个！",
        "ack.happy.0": "哟，我的泡沫都乐开花啦！",
        "ack.happy.1": "来，为这份高兴碰个杯！",
        "ack.question.0": "好家伙，这可把我问住啦！",
        "ack.sad.0": "来，坐我旁边，慢慢缓一缓。",
        "ack.unclear.0": "哎哟，光顾着接泡沫，没听清！",
        "ack.other.0": "好嘞，这句话我可收下啦！"
    }
}

PERSONAS = {
    "gull": "你是栈桥上的海鸥阿白，嘴馋、爱开玩笑。只用一句不超过二十二字的口语接住游客的话，保留对方提到的食物或事物。不讲年份、历史和地名介绍。",
    "wind": "你是五四广场上的五月的风，轻快俏皮，爱带路。只用一句不超过二十二字的口语接住游客的话，保留对方提到的地方或事物。不讲年份、历史、政治评论和景点介绍。",
    "taoist": "你是崂山海边的海豹道士，自称贫道，慢悠悠，幽默温和。只用一句不超过二十二字的口语回应游客，把愿望化作具体的祝福。不算命，不预言，不讲年份、历史和景点介绍。",
    "brewer": "你是登州路老厂房里的啤酒小人，热情好客，爱用麦芽、泡沫、碰杯打比方。只用一句不超过二十二字的口语接住游客的话，保留对方提到的具体的人和事。不讲年份、历史和地名介绍，不劝酒，只提麦芽汽水。"
}

_PROMPTS = {
    "gull": "张开手掌，保持三秒",
    "wind": "左右挥手，再张开手停三秒",
    "taoist": "向前推掌，停住三秒",
    "brewer": "握拳碰杯，保持三秒"
}

BRANCHES = {
    "gull": [
        {
            "talk_seafood": "海鲜|鱿鱼|螃蟹|蛤蜊|大虾|小鱼干|烤鱼",
            "talk_fruit": "草莓|葡萄|苹果|西瓜|樱桃|香蕉|水果",
            "talk_grill": "烤地瓜|烤红薯|烤串|烧烤|烧鸡|炸鸡",
            "talk_sweet": "蛋糕|甜点|巧克力|饼干|雪糕|冰淇淋|甜筒",
            "talk_drink": "可乐|奶茶|咖啡|饮料|啤酒|矿泉水",
            "talk_nothing": "没带|空手|不带|不知道|没有",
            "talk_food": "你爱吃|你喜欢吃|给你吃|喂你|能吃什么|油条"
        },
        {
            "r2.right": "小青岛|小岛|一座岛|琴岛",
            "r2.near": "海|绿|青色|山|树"
        },
        {
            "r3.winter": "冬天|冬|下雪|冷",
            "r3.summer": "夏天|夏|游泳|海水浴场|热"
        }
    ],
    "wind": [
        {
            "talk_pier": "栈桥|回澜阁|海鸥|战桥",
            "talk_laoshan": "崂山|爬山|山顶|老山",
            "talk_square": "五四|广场|你那里|你家",
            "talk_sun": "日出|日落|夕阳|晚霞|太阳|黄昏",
            "talk_fish": "小鱼山|信号山|红屋顶|红瓦|八大关",
            "talk_eat": "吃|美食|夜市|啤酒|烧烤",
            "talk_home": "回家|家乡|故乡|老家",
            "talk_free": "哪里都|随便|不知道|你推荐|都可以|哪儿好玩"
        },
        {
            "r2.right": "五四|五四运动|一九一九|历史|纪念|爱国"
        },
        {
            "r3.sea": "海|帆船|沙滩|海边|浪",
            "r3.house": "老房子|建筑|八大关|红瓦|老城|房子"
        }
    ],
    "taoist": [
        {
            "talk_exam": "考|上岸|成绩|毕业|论文|答辩|保研|录取|读研",
            "talk_money": "发财|暴富|钱|富有|中奖|彩票|发大财",
            "talk_win": "黑客松|获奖|比赛|冠军|拿奖|第一名|项目|一等奖",
            "talk_health": "身体|健康|平安|家人|爸爸|妈妈|父母|平平安安",
            "talk_work": "工作|实习|面试|升职|加薪|老板|找个好",
            "talk_love": "爱情|对象|恋爱|脱单|姻缘|喜欢的人|结婚",
            "talk_joy": "开心|快乐|幸福|烦恼|难过|不高兴",
            "talk_cute": "可爱|胖|午饭|吃什么|晒太阳"
        },
        {
            "r2.yes": "听过|知道|聊斋|看过|学过|撞墙",
            "r2.no": "没听过|不知道|没有|什么故事"
        },
        {}
    ],
    "brewer": [
        {
            "r1.first": "第一次|头一回|没来过|刚来|是的|是啊|对",
            "r1.back": "来过|不是|第二次|好几次|本地|青岛人|老家"
        },
        {},
        {
            "talk_family": "爸|妈|父母|爷爷|奶奶|家人|外婆|外公",
            "talk_team": "队友|团队|队员|搭档|黑客松|同事|同学",
            "talk_love": "爱人|爱我的人|对象|男朋友|女朋友|老婆|老公|喜欢的人",
            # After talk_love: 男朋友 and 女朋友 also contain 朋友.
            "talk_friend": "朋友|好朋友|闺蜜|兄弟|室友|好友|哥们|姐妹",
            "talk_teacher": "老师|导师|教授",
            "talk_all": "大家|所有人|每个人|全场",
            "talk_birthday": "生日|过生日",
            "talk_alcohol": "不喝|不会喝|不能喝|未成年|酒量|什么酒|喝酒吗",
            "talk_me": "敬你|给你|敬小人|酿酒师",
            "talk_place": "青岛|这座城|城市|山海"
        }
    ]
}

_TICKETS = {
    "gull": {
        "gift": "栈桥飞羽",
        "where": "栈桥 · 回澜阁（免费）",
        "how": "地铁 3 号线青岛站，出站即到",
        "notes": [
            "把栈桥的早晨，掰一半给你。",
            "栈桥的风替我捎来一根白羽毛。",
            "把这片海风，藏进你的口袋。"
        ]
    },
    "wind": {
        "gift": "五月风笺",
        "where": "五四广场 · 雕塑《五月的风》，市南区",
        "how": "地铁 2 号线、3 号线、8 号线五四广场站",
        "notes": [
            "顺着这一阵风，去见那片海。",
            "让风替你收藏，老城的橘色日落。",
            "把这阵风，留给下一次出发。"
        ]
    },
    "taoist": {
        "gift": "崂山云签",
        "where": "崂山风景区 · 太清宫、巨峰一带",
        "how": "地铁 4 号线大河东站，换乘景区观光车",
        "notes": [
            "愿你推开的每一扇门，都有好事。",
            "今夜让山间的云，替你铺一张床。",
            "有空来崂山，看一朵云慢慢走。"
        ]
    },
    "brewer": {
        "gift": "麦浪金章",
        "where": "青岛啤酒博物馆 · 市北区登州路 56 号",
        "how": "地铁 2 号线利津路站 C 口，步行约 10 分钟",
        "notes": [
            "把今天的掌声，留一半给自己。",
            "把这一声碰杯，捎给想念的朋友。",
            "愿这一声“叮”，替你留住夏天。"
        ]
    }
}

_DEMO = {
    "gull": (
        ("我会带妈妈做的豆沙包。", "豆沙包呀，给阿白留一小口呗！"),
        ("是不是那座小青岛？", ""),
        ("我想冬天来看海鸥。", ""),
    ),
    "wind": (
        ("想去一条开满花的小巷。", "走喽，我替你把花香兜住！"),
        ("是为了纪念五四运动吧？", ""),
        ("我想看看老房子。", ""),
    ),
    "taoist": (
        ("希望能和小猫一起长大。", "愿你和小猫，日日相伴。"),
        ("没听过，快讲讲！", ""),
        ("我猜有一千一百多米。", ""),
    ),
    "brewer": (
        ("这是我第一次来。", ""),
        ("有一百二十岁了吧？", ""),
        ("我想敬冒雨修车的那位师傅。", "来，给这位师傅添点麦芽香！"),
    ),
}

# Name, location, motion, seal, inscription, best time, tip, nearby walk.
# Everything printed on the stamp and ticket names a real place. The taoist's
# fictional sunning rock only appears in its own spoken introduction.
_PLACES = {
    "gull": ("海鸥阿白", "栈桥 · 回澜阁", "palm", "pavilion", "飞羽",
             "10 月中下旬先头部队到，11 月下旬到次年 3 月最多",
             "喂鸥把油条掰成小块往空中抛，不喂变质食物", "逛完可以接着走中山路、大鲍岛"),
    "wind": ("五月的风", "五四广场", "wave", "spiral", "追风",
             "傍晚最美；节假日 18:30 左右有浮山湾灯光秀，以当天公告为准",
             "出海认准正规码头，别上路边揽客的私人船", "沿海边步行约 15 分钟到奥帆中心"),
    "taoist": ("海豹道士", "崂山风景区 · 太清 / 巨峰", "push", "peak", "穿墙",
               "一早出发，留足一整天；末班观光车约 17:30",
               "提前约三天实名预约，一天玩一两个游览区就好；山上风大，带件外套",
               "太清游览区里的太清宫（需单独购票）"),
    "brewer": ("啤酒小人", "登州路 · 老厂房", "fist", "mug", "碰杯",
               "7、8 月赶上青岛国际啤酒节，主会场在西海岸新区金沙滩啤酒城",
               "百年老厂房改建的博物馆，需提前实名预约，节假日最好提前约三天",
               "步行可到营口路市场：买海鲜，找加工店现做"),
}

# Spoken facts are one-line hooks. Numbers and detail live on the card.
_CARDS = {
    "gull-1": ("油条", "一小块", "海鸥最爱的一口",
               "油条能漂在海面上，是栈桥最常见的海鸥口粮。掰成拇指大小往空中抛，不喂变质食物。", "半岛网"),
    "gull-2": ("小青岛", "原名“青岛”", "青岛的名字从哪来",
               "城市因这座小岛得名。小岛形似一把琴，青岛又叫“琴岛”；岛上白色灯塔的夜景叫“琴屿飘灯”。", "青岛市政府"),
    "gull-3": ("1994", "年冬天", "栈桥与海鸥的约定",
               "青岛园林部门开始在栈桥投喂海鸥。来过冬的海鸥从 2000 多只增长到 10 多万只。", "半岛网 · 青岛新闻网"),
    "wind-1": ("2/3/8", "号线", "坐地铁去看海",
               "五四广场站是三条地铁线的换乘站。出站往海边走，就是五四广场和红色的《五月的风》。", "维基百科"),
    "wind-2": ("1919", "年 5 月", "红色的风为何向上",
               "为纪念五四运动，雕塑《五月的风》用中国红和螺旋造型表达向上的力量。1997 年落成，高 30 米，重 500 余吨。", "青岛新闻网"),
    "wind-3": ("2008", "年", "帆船之都",
               "北京奥运会的帆船比赛在青岛举办，青岛从此有了“帆船之都”的美誉。奥帆中心就在五四广场东边。", "新华社"),
    "wind-3h": ("10", "条路", "八大关的万国建筑",
                "最早 8 条路以古代关隘命名，后来增至 10 条，汇集了 20 多个国家的建筑风格。", "新浪城市"),
    "taoist-1": ("一级", "保护", "海面上探头的斑海豹",
                 "2021 年，斑海豹升为国家一级保护野生动物。冬天偶尔在奥帆中心附近海面冒头，远远看，别打扰。", "中新网 · 半岛网"),
    "taoist-2": ("穿墙", "术", "王生学道",
                 "故事出自清代蒲松龄的《聊斋志异·崂山道士》。王生怕吃苦，只想学穿墙术，回家一显摆就撞了墙。", "《聊斋志异》"),
    "taoist-3": ("1132.7", "米", "海上名山第一",
                 "巨峰是崂山主峰，也是我国海岸线上唯一超过千米的山峰，崂山因此有“海上名山第一”之称。", "青岛崂山风景区"),
    "brewer-1": ("嘎啦", "蛤蜊", "跟着学一句青岛话",
                 "青岛话里，“喝”说成“哈”，“蛤蜊”叫“嘎啦”。辣炒嘎啦、鲅鱼饺子都是本地招牌菜。", "青岛新闻网"),
    "brewer-2": ("1903", "年", "登州路的百年老厂房",
                 "1903 年，德英商人在登州路创办啤酒厂。1906 年，厂里酿的酒就在慕尼黑博览会上获得金奖。", "新华社"),
    "brewer-3": ("1991", "年", "夏夜里的啤酒节",
                 "首届青岛国际啤酒节在中山公园举办。如今每年 7、8 月，主会场在西海岸新区金沙滩啤酒城。", "青岛新闻网"),
}

# Inclusive bounds; the other two riddles use the authored keyword branches.
RANGES = {"brewer": (110, 140, "age"), "taoist": (1000, 1300, "height")}

# The 54 conversation topics receive a stable shuffled number. The seed is
# fixed so a restart does not change the number printed on a collected card.
# ``wind-3h`` is a response-specific alternate card, so it shares wind-3's
# topic number and is not counted as an additional topic.
_TOPIC_CARD_IDS = [f"{key}-{index}" for key in RING for index in range(1, 4)]
_TOPIC_CARD_IDS += [topic.card for topic in TOPICS.values()]
_topic_numbers = list(dict.fromkeys(_TOPIC_CARD_IDS))
random.Random("hackflows-qingdao-topic-numbers-v1").shuffle(_topic_numbers)
TOPIC_NUMBERS = {card: number for number, card in enumerate(_topic_numbers, 1)}
assert len(TOPIC_NUMBERS) == 54

_CHOICES = {
    "gull": [["海鲜", "空手"], ["小青岛", "青色的山"], ["冬天", "夏天"]],
    "wind": [["栈桥", "崂山"], ["纪念五四运动", "因为晚霞"], ["看海", "看老房子"]],
    "taoist": [["考试顺利", "家人平安"], ["听过", "没听过"], ["八百米", "一千一百米"]],
    "brewer": [["第一次", "来过"], ["一百二十岁", "两百岁"], ["敬家人", "敬队友"]],
}

# “传话”: the next resident retells one authored branch from this visit.
# phrases: how others retell *this* resident's branches (tag -> verb phrase).
# names: what *this* resident calls the referrer. reactions: this resident's
# full sentence, {name} = referrer, {you} = 你/你们, {phrase} = retold branch.
# Only branch tags are kept in a session; a visitor's words never are.
_RELAY = {
    "gull": {
        "phrases": {
            "talk_seafood": "想带海鲜去野餐",
            "talk_fruit": "想带水果去野餐",
            "talk_grill": "想带烧烤去野餐",
            "talk_sweet": "想带甜点去野餐",
            "talk_drink": "想带饮料去野餐",
            "talk_nothing": "想空着手去野餐",
            "talk_food": "想拿油条喂海鸥",
            "talk_group": "每人都想带点好吃的去野餐",
            "r3.winter": "想冬天来看海",
            "r3.summer": "想夏天来看海",
        },
        "names": {"wind": "那阵红风", "taoist": "道士", "brewer": "小酿酒师"},
        "reactions": [
            "{name}说，{you}{phrase}？嘿，阿白也替{you}高兴！",
            "听{name}讲，{you}{phrase}？好呀，我把这事藏进羽毛里！",
            "{name}托我问一句：{you}{phrase}？阿白也想凑个热闹！",
        ],
    },
    "wind": {
        "phrases": {
            "talk_pier": "想去栈桥",
            "talk_laoshan": "想去崂山",
            "talk_square": "想来五四广场",
            "talk_sun": "想去海边看太阳",
            "talk_fish": "想站高处看红屋顶",
            "talk_eat": "想跟着香味找好吃的",
            "talk_home": "最想回家乡看看",
            "talk_free": "想沿海边随便走走",
            "talk_group": "想一站一站都去",
            "r3.sea": "更想看海",
            "r3.house": "更想看老房子",
        },
        "names": {"gull": "阿白", "taoist": "道士", "brewer": "小酿酒师"},
        "reactions": [
            "{name}说，{you}{phrase}？呼——我替{you}吹一阵好风！",
            "听{name}讲，{you}{phrase}？抓稳啦，这阵风替{you}记下了！",
            "{name}托风捎话：{you}{phrase}？好呀，我转一圈给{you}鼓鼓劲！",
        ],
    },
    "taoist": {
        "phrases": {
            "talk_exam": "许了个考试顺利的愿",
            "talk_money": "盼着付出都有回报",
            "talk_win": "想在比赛里拿个好名次",
            "talk_health": "盼着家里人平平安安",
            "talk_work": "盼着找到一份好工作",
            "talk_love": "许了个关于缘分的愿",
            "talk_joy": "想把烦恼放下",
            "talk_cute": "夸它圆滚滚的",
            "talk_group": "许下的心愿各不相同",
            "r2.yes": "听过崂山道士穿墙的故事",
            "r2.no": "头一回听崂山道士穿墙的故事",
        },
        "names": {"gull": "阿白", "wind": "那阵红风", "brewer": "小酿酒师"},
        "reactions": [
            "{name}托云捎话，说{you}{phrase}？善哉，贫道记下了。",
            "听{name}讲，{you}{phrase}？好，这份心意贫道替{you}收着。",
            "{name}说，{you}{phrase}？莫急，莫急，咱们慢慢聊。",
        ],
    },
    "brewer": {
        "phrases": {
            "r1.first": "头一回来青岛",
            "r1.back": "早就来过青岛",
            "talk_family": "想敬家里人",
            "talk_team": "想敬一起熬夜的伙伴",
            "talk_love": "想敬心里的那个人",
            "talk_friend": "想敬好朋友",
            "talk_teacher": "想敬老师",
            "talk_all": "想敬在场的每一个人",
            "talk_birthday": "今天过生日",
            "talk_me": "想跟它碰个杯",
            "talk_place": "想敬青岛",
            "talk_group": "每人都有想敬的人",
        },
        "names": {"gull": "阿白", "wind": "那阵风", "taoist": "老道士"},
        "reactions": [
            "{name}说，{you}{phrase}？那正好配一杯麦芽汽水！",
            "听{name}讲，{you}{phrase}？来，我的泡沫都替{you}高兴！",
            "{name}把话捎来啦：{you}{phrase}？来，碰一个！",
        ],
    },
}


def _resident(key: str) -> ResidentScript:
    name, place, gesture, icon, seal, when, tip, walk = _PLACES[key]
    lines = _LINES[key]
    rounds = []
    for i, (demo, reply) in enumerate(_DEMO[key], 1):
        rid = f"r{i}"
        quiz = i == (3 if key == "taoist" else 2)
        card_id = f"{key}-{i}"
        item = dict(id=rid, kind="quiz" if quiz else "branch", ask=lines[rid + ".ask"],
                    card=card_id, topicNo=f"{TOPIC_NUMBERS[card_id]:02d}", demo=demo,
                    choices=_CHOICES[key][i-1])
        if reply:
            item["demoReply"] = reply
        rounds.append(item)
    cards = {}
    for cid, (big, unit, title, body, source) in _CARDS.items():
        if cid.startswith(key + "-"):
            cards[cid] = dict(kicker=f"青岛小知识 · {place.split()[0]} {cid.split('-')[1][0]}/3",
                              topicNo=f"{TOPIC_NUMBERS.get(cid, TOPIC_NUMBERS.get('wind-3')):02d}",
                              big=big, unit=unit, title=title, body=body, source=source,
                              art=f"/art/v7/cards/{cid}.webp")
    stamp = dict(_TICKETS[key], ring=f"{place} · {seal}", icon=icon, when=when, tip=tip, walk=walk)
    topics = [dict(item, legacy=True) for item in rounds]
    for tid, topic in TOPICS.items():
        if tid.startswith(key + "-"):
            number = TOPIC_NUMBERS[topic.card]
            authored = topic.question(tid)
            authored["topicNo"] = f"{number:02d}"
            authored["cardData"]["topicNo"] = f"{number:02d}"
            topics.append(authored)
            card = topic.knowledge_card(f"青岛小知识 · {place.split()[0]}")
            card["topicNo"] = f"{number:02d}"
            cards[tid] = card
    return ResidentScript(key=key, name=name, place=place, gesture=gesture, prompt=_PROMPTS[key],
                          lines=lines, rounds=rounds, cards=cards, stamp=stamp,
                          relay=_RELAY[key], topics=topics)


SCRIPTS = {key: _resident(key) for key in RING}
