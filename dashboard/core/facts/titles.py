"""What an announcement is about, worked out from the source's own type and its title: ``classify`` gives ``(kind, level)``.

The kinds are the letters of ``model.LABELS``. Level 1 is important, 2 is of less weight, 3 and 0 are 其他: a daily buy-back
return (3), or a title no rule knows (``N``, 0). ``None`` means that the filing is not stored at all (prospectus supplements and
insiders' forms of US companies).

The type decides first, the title second: a title that begins with the company's name was once missed for whole companies. Then
come tables of rules, read from the top; the first that fits decides. Their order is part of the rules. They were written from
judged titles in four rounds; what the later rounds added stands in ``MAINLAND_FIRST`` and ``HONG_KONG_FIRST``, because the
mainland copy inside a Hong Kong 海外监管公告 is read with the first round's rules only. Mainland and Hong Kong titles are read
without their spaces; a quantity such as ``.{0,16}`` counts characters of that.

A change of any rule gives ``VERSION`` a new number: ``store.relabel`` then works kind and level out anew for what is stored.
No clock, no network, no database.
"""
from __future__ import annotations

import re
from typing import Iterable, List, NamedTuple, Optional, Pattern, Sequence, Tuple

from core.facts.model import FORECAST_TYPES, REPORT_TYPES
from core.market.instruments import CN, HK

VERSION = 2                              # 2: the source writes [Amend] before the title of an amended US filing and leaves its form as it is

Label = Tuple[str, int]
NOTHING: Label = ('N', 0)


class Rule(NamedTuple):
    kind: str
    level: int
    has: Pattern
    also: Optional[Pattern] = None       # the title must have this too
    but: Optional[Pattern] = None        # and must not have this
    less: Optional[Pattern] = None       # with this it is level 2


def _rule(kind: str, level: int, has: str, *, also: str = '', but: str = '', less: str = '') -> Rule:
    return Rule(kind, level, re.compile(has), *(re.compile(part) if part else None for part in (also, but, less)))


def _first(rules: Sequence[Rule], text: str) -> Optional[Label]:
    for rule in rules:
        if (rule.has.search(text) and (rule.also is None or rule.also.search(text))
                and (rule.but is None or not rule.but.search(text))):
            return rule.kind, 2 if rule.less is not None and rule.less.search(text) else rule.level
    return None


# -- the mainland -----------------------------------------------------------------------------------------

NOT_THE_REPORT = re.compile('意见|说明|更正公告|提示性')
NOT_THE_FORECAST = re.compile('意见|说明会|会计师')
HONG_KONG_COPY = re.compile('[HＨ]股公告|港股公告')

BESIDE_THE_LETTER = '会计师|律师|保荐|核查|证券股份|证券有限|专项说明'
LETTER = '问询函|关注函|监管工作函|监管函'
HOLDINGS_CHANGE = '减持|增持|被动稀释'
CONTROL = '权益变动|控制权|实际控制人.{0,6}变更|控股股东.{0,6}变更|协议转让'
A_ROUND_NUMBER = r'触及\d*%?1?%|触及.{0,4}整数倍'           # 触及1%刻度: a step on the way, not a plan or its end

MAINLAND_FIRST = (
    _rule('R', 1, r'^\d{4}(年度|年半年度|年年度|年中期)报告(全文)?([（(].{0,8}[)）])?$', but='英文|摘要'),
    _rule('N', 0, '主办人|激励.*购买股份|翌日披露'),
    _rule('M', 1, '战略重组|重大资产重组', but='意见|说明|报告书|摘要|审计|评估', less='进展'),
    _rule('N', 0, '(董事会|监事会).{0,8}换届选举的公告$'),
    _rule('N', 0, '首次公开发行.*(配售结果|发行公告|中签|询价|安排|招股)|转股.{0,8}停牌|持股计划.*转增'),
    _rule('N', 0, '(票据|融资券|债务融资工具|公司债|金融债).*(注册|核准|批复)'),
    _rule('Q', 2, '更正公告|更正说明', but='意见|会计师'),
    _rule('U', 2, '归属.{0,8}(结果|股份).{0,8}(上市|流通)'),
    _rule('C', 1, '重大.{0,6}合同', but='意见', less='进展'),
    _rule('H', 1, '违规(减持|买卖|增持)|短线交易|股份变动计划', but='意见'),
    _rule('L', 1, '案件|判决', but='意见'),
    _rule('P', 2, '冻结', also='解除|解冻', but='及(轮候)?冻结|新增'),
    _rule('M', 1, '发行股份.{0,12}购买资产.*(预案|进展|复牌)', but='意见|摘要', less='进展'),
)
MAINLAND = (
    _rule('N', 0, '募集说明书|招股|财务事项的说明|舆情|说明会|集体接待日'),
    _rule('Q', 2, '异常波动'),
    _rule('K', 2, r'(关于|公司)\S{2,14}(基金|子公司|银行|证券)\d{4}年.*业绩快报'),                       # of a company it holds
    _rule('G', 2, '整改报告', also='监管|证监局|处罚|警示'),
    _rule('G', 1, '监管警示|监管关注'),
    _rule('G', 1, '工作函', but=BESIDE_THE_LETTER + '|审核|落实函', less='延期'),
    _rule('O', 2, '(运营|经营|营运|生产)数据|主要财务数据', but='季度报告|业绩快报'),
    _rule('H', 1, '询价转让|国有股权.{0,8}划转|无偿划转|行政划转', but='意见|核查|询价转让计划.*(中信|中金|证券)'),
    _rule('B', 1, '回购', also='实施结果|实施完毕|完成|注销', but='限制性|激励|优先股|债|意见|前十'),
    _rule('D', 2, '(末期|中期|年度|特别)股息', but='优先股|会议'),
    _rule('L', 1, '累计.{0,6}(新增)?.{0,4}(诉讼|仲裁)', but='意见'),
    _rule('I', 1, '不特定对象', but='问询|意见|报告|回复|说明|论证|前次'),
    _rule('M', 2, '放弃.{0,10}(优先|认购|认缴)|增资扩股|引入.{0,4}战略投资', but='意见|评估|审计'),
    _rule('A', 2, '聘任.{0,8}(会计师事务所|审计机构)', but='续聘|变更|改聘|更换|履职|意见|制度|选聘'),      # perhaps the same one again
    _rule('N', 0, '公司债券', but='可转换'),
    # The exchange and the regulator come before every reason to leave a title out.
    _rule('G', 1, '立案|行政处罚|处罚决定|处罚事先|市场禁入|公开谴责|通报批评|纪律处分|警示函|责令改正|监管措施|监督管理措施|留置|刑事'
                  '|被调查|协助调查|监察委|监委'),
    _rule('N', 0, LETTER, also=BESIDE_THE_LETTER),
    _rule('I', 2, LETTER, also='审核问询|审核意见|发行.*问询|落实函'),
    _rule('G', 1, LETTER, less='延期'),
    _rule('E', 1, '(无法表示|保留意见|否定意见|非标准)', but='独立董事|审计委员会|监事会'),
    _rule('K', 1, '业绩快报'),
    _rule('F', 1, '业绩预告|业绩预增|业绩预亏|业绩预减|业绩预盈|盈利预告|业绩修正|预计.{0,12}(亏损|扭亏)', but='会计师|说明会'),
    _rule('S', 1, '延期披露|无法.{0,6}披露|停牌|复牌|退市|风险警示|终止上市|暂停上市|摘牌',
          but='优先股|转股|可转债|转债|债券|意见|说明$'),
    _rule('E', 1, '差错更正|前期差错|追溯(调整|重述)', but='意见|鉴证|专项说明|会计师'),
    _rule('E', 2, '计提.{0,24}(减值|损失)|减值准备|商誉减值', but='意见|会计师|说明$'),
    _rule('A', 1, '(变更|改聘|更换|解聘).{0,12}(会计师事务所|审计机构)|(会计师事务所|审计机构).{0,4}变更|聘任.{0,8}会计师事务所',
          but='续聘|意见|履职|质控|项目合伙人|签字'),
    _rule('U', 1, '解除限售.{0,14}(上市|流通)|限售股.{0,16}(上市|流通)|解禁', but='意见|保荐|核查', less='激励|限制性股票'),
    _rule('B', 1, '回购', but='限制性股票|激励|优先股|债券|资产支持|意见|前十|债权人|回购义务',
          less='进展|首次|达到|比例|专用|承诺函|贷款|价格上限|报告书|调整'),
    _rule('H', 2, HOLDINGS_CHANGE, also='进展|过半|时间|触及|1%|整数倍|实施安排', but='意见|承诺|完成|结果|完毕|届满'),
    _rule('H', 2, HOLDINGS_CHANGE, also=A_ROUND_NUMBER, but='意见|承诺|结果|计划公告|方案'),
    _rule('H', 1, HOLDINGS_CHANGE, but='意见|承诺'),
    _rule('H', 2, CONTROL, also=A_ROUND_NUMBER, but='意见|简式|详式|报告书|结果|计划公告|方案'),
    _rule('H', 1, CONTROL, but='意见|简式|详式|报告书'),
    _rule('L', 1, '诉讼|仲裁', but='意见|证券纠纷.*说明', less='进展'),
    _rule('R', 1, r'^(\d{4}年)?(第?[一二三四]季度|第?[一三]季|半年度|年度|中期|年)?报告(全文)?(（.{0,6}）|\(.{0,6}\))?$'
                  r'|^\d{4}年(年度|半年度|第?[一三]季度|第[一三]季度|年)报告(全文)?'
                  r'(（(更正|修订|更新).{0,4}）|\((更正|修订|更新).{0,4}\))?$'),
    _rule('D', 1, '利润分配|分红|权益分派|派息|现金红利|特别股息|转增', but='优先股|债券|说明会|意见|规划|转债|回购价格',
          less='实施|H股股东|不进行'),
    # What goes with something else: opinions, meeting papers, rules of the house, the daily business of a treasury.
    _rule('N', 0, '法律意见|核查意见|专项意见|独立意见|审核意见|鉴证|摘要|英文|简版|述职|履职|独立性|评估报告|估值报告|审计报告|审阅报告'
                  '|专项报告|专项说明|会议资料|会议文件|股东大会文件|股东会文件|受托管理|跟踪评级|信用评级|关注公告|评级|制度|管理办法'
                  '|议事规则|工作细则|实施细则|章程|声明与承诺|承诺函|候选人|提名人|汇总表|投资者关系活动|调研|说明会|集体接待日|自查|名单'
                  '|内幕信息知情人|保荐|持续督导|财务顾问|督导|通知债权人|债权人|薪酬|责任险|独立董事专门会议|可行性|环境、社会|社会责任'
                  '|可持续发展|ESG|内部控制|第三支柱|行动方案|回报规划|财务预算|工作报告|月报表|翌日披露|表决权|前十大|前十名|前10'
                  '|召开.{0,24}(股东|董事会|会议)|(股东大会|股东会).{0,14}(通知|通告|决议|投票|表决|延期|取消)|临时提案'
                  '|(董事会|监事会).{0,24}(决议|会议通告|会议召开|召开日期)|董事会会议|理财|套期保值|外汇|衍生品|三方监管|授信|担保'
                  '|注册资本|工商变更|专户', but='辞职|辞任|离任|聘任'),
)
# The heads of a company, and their deputies, who count less.
DEPUTY = re.compile('副(董事长|总经理|总裁|行长)')
HEADS = '董事长|总经理|总裁|行长|首席执行官|财务总监|财务负责人|首席财务官|总会计师'
DEPUTY_CHANGES = re.compile('副(董事长|总经理|总裁|行长).{0,16}(辞|离任|变更|退休|聘任|任职资格)'
                            '|(辞|离任|聘任).{0,16}副(董事长|总经理|总裁|行长)')
A_HEAD = re.compile('董事长|总经理|总裁|行长|财务总监|财务负责人')
PLEDGED = '质押|冻结|司法拍卖|轮候'
MAINLAND_LAST = (
    _rule('X', 1, f'({HEADS}).{{0,16}}(辞|离任|变更|退休|聘任|代行|任职资格|调整|选举)'
                  f'|(辞|离任|变更|退休|聘任|代行|选举|代为履行).{{0,16}}({HEADS})'),
    _rule('X', 2, '高级管理人员.{0,10}(离任|辞|变动|聘任)|聘任.{0,6}高级管理人员|换届'),
    _rule('I', 1, '向特定对象发行|非公开发行|增发|配股|配售|发行.{0,10}(可转换|可转债|H股|存托凭证)'
                  '|可转换公司债券.{0,8}(预案|发行完成|发行结果)|发行股份购买|定向发行',
          but='意见|(一般性|一般)授权的|募集资金|报告书|持有人'),
    _rule('I', 2, '向下修正|强制赎回|提前赎回.*转债|转债.*(提前)?赎回', but='暂不|不向下|不提前|提示性'),
    _rule('C', 1, '重大合同|中标|定点|重大订单|供货协议|销售合同|采购协议|长单', less='进展'),
    _rule('M', 1, '收购|出售|重大资产|购买资产|资产置换|股权转让|转让.{0,16}股权|处置.{0,16}股权|吸收合并|合并重整|重整|破产|私有化|要约'
                  '|战略投资者|分拆', but='意见|评估|审计|说明$|报告书|问答|承诺', less='进展|吸收合并.*全资|全资子公司.*吸收合并'),
    _rule('P', 1, PLEDGED, also='冻结|拍卖|平仓'),
    _rule('P', 2, PLEDGED),
    _rule('O', 2, '产销快报|产销数据|销售情况简报|经营数据|经营情况(简报|公告)|月.{0,6}(销量|产量)|主要经营数据|新签合同|合同销售'),
)
AN_EVENT = ('火情|事故|停产|火灾|召回|复产|爆炸|终止.{0,16}(项目|投资)|不可抗力|获准|获得.{0,14}(批准|批件|注册)|投资建设|对外投资'
            '|投资设立')
MAINLAND_LAST += (
    _rule('M', 2, AN_EVENT, also='投资|项目'),
    _rule('Q', 2, AN_EVENT),
    _rule('Q', 2, '^(重要事项|重大事项|更正|补充|澄清|提示性|自愿性?|自愿披露|相关事项|其他).{0,8}公告$|媒体报道|传闻|澄清|异常波动|风险提示'
                  '|相关事项|有关事项', but='意见|激励'),
)

# Money that is not paid back in time, whatever else the title says; and the meetings and loans on the way there.
UNPAID = re.compile('宽限期|(债券|票据|债务|借款|本息|本金|贷款).{0,16}(展期|逾期)|(未能|无法|不能).{0,10}(兑付|偿付|偿还|支付)'
                    '|本息.{0,6}偿付安排|债务.{0,4}违约')
NOT_UNPAID = re.compile('意见|核查|会计师')
CREDITORS = re.compile('持有人会议|股东借款|(股东|集团).{0,8}向公司.{0,30}借款')
NOT_CREDITORS = re.compile('意见|受托管理')


def _without_name(title: str) -> str:
    """The title without the short name the source puts before it (「兴业银行:…」); 「港股公告:…」 is part of the title."""
    name, colon, rest = title.partition(':')
    return rest.strip() if colon and not HONG_KONG_COPY.search(name) else title.strip()


def _bare(title: str) -> str:
    """What the tables read: no spaces, no name of the company in front."""
    text = re.sub(r'\s+', '', title)
    text = re.sub('^[^:：]{2,10}[:：]', '', text)
    text = re.sub(r'^\[?H股公告\]?[:：]?\(?', '', text)
    return re.sub('^[^关]{2,16}股份有限公司(?=.{4})', '', text)


def _mainland_table(title: str, first: Sequence[Rule] = ()) -> Label:
    text = _bare(title)
    found = _first(first, text) or _first(MAINLAND, text)
    if found:
        return found
    short = DEPUTY.sub('副职', text)
    if DEPUTY_CHANGES.search(text) and not A_HEAD.search(short):
        return 'X', 2
    return _first(MAINLAND_LAST, short) or NOTHING


def _mainland(title: str, codes: frozenset) -> Label:
    title = _without_name(title)
    if not codes.isdisjoint(REPORT_TYPES) and not NOT_THE_REPORT.search(title):
        found = 'R', 1
    elif codes & FORECAST_TYPES and not NOT_THE_FORECAST.search(title):
        found = 'F', 1
    else:
        found = _mainland_table(title, MAINLAND_FIRST)
        if found[1] != 1 and UNPAID.search(title) and not NOT_UNPAID.search(title):
            found = 'W', 1
        elif found[1] == 0 and CREDITORS.search(title) and not NOT_CREDITORS.search(title):
            found = 'W', 2
    # The Hong Kong copy of a report counts less; another copy may be the only trace of an event.
    return ('R', 2) if found == ('R', 1) and HONG_KONG_COPY.search(title) else found


# -- Hong Kong --------------------------------------------------------------------------------------------

RESULTS_TYPES = frozenset({'011001003005', '011001003007', '011001003011'})
DAILY_RETURN = '011005001'
RETURNS = ('011005', '011006')                                            # daily and monthly returns
PAPERS_BESIDE = ('011007', '011009', '011011', '011021')                 # circulars, proxy forms, prospectuses
PAPERS = PAPERS_BESIDE + ('011017',)
MORE_PAPERS = PAPERS + ('011004', '011010')
FOREIGN_COPY = '海外监管公告'                                                # what the company told another exchange
OPENING = re.compile(r'^(自愿性?公告及)?(海外监管公告|公告|自愿性?公告|自愿公布|内幕消息公告?)[-—–:：及,，()（）\s]*(.*)$')

HONG_KONG_FIRST = (
    _rule('F', 1, '估计.{0,4}业绩'),
    _rule('N', 0, '(奖励|激励)计划.{0,8}购买股份'),
    _rule('N', 0, '(董事会|监事会).{0,12}决议公告'),
    _rule('H', 1, '股东.{0,4}(增持|减持)|(增持|减持).{0,4}股份'),
    _rule('S', 1, '覆核.{0,8}决定|上市(科|委员会).{0,6}决定'),
)
HONG_KONG_ASIDE = _rule('N', 0, '委任独立财务顾问|豁免严格遵守|过户登记处|总资产明细|资产净值|持有人大会|申请版本|申請版本|展示文件|整体协调人')
A_DEAL = _rule('M', 1, '(主要|须予披露).{0,3}交易', less='补充|澄清|进展|完成')
HONG_KONG_SECOND = (
    _rule('N', 0, '永久.*分派'),
    _rule('S', 1, '(暂停|停止|恢复)买卖'),
    _rule('I', 1, '(根据|按).{0,4}(一般|特别).{0,2}授权.{0,14}(配售|认购|发行)|配售(新|现有|协议|代理)|认购(新股|协议)',
          but='股东(周年|特别)?大会', less='完成|延长|延期|进展'),
    _rule('M', 1, '关连交易', also='收购|出售|物业|股权|合资|合营', but='持续', less='豁免|补充|进展'),
    _rule('M', 1, '合营|合资'),
    A_DEAL,
    _rule('C', 2, '战略合作|框架协议|谅解备忘录', but='持续'),
    _rule('M', 1, '债务(管理|重组)', less='进展'),
    _rule('B', 1, '回购', also='计划|完成|A股', but='授权'),
    _rule('R', 1, '综合(财务)?业绩|经审[核计].{0,6}业绩'),
    _rule('O', 2, '财务信息|财务资料|财务数据'),
    _rule('Q', 1, '转往主板|转板'),
)
A_NOTICE_ONLY = _rule(
    'N', 0, r'(通告|代表委任表格|通知信函|函件|回条|登记股东|登记持有人|公司通讯|企业通讯|一般授权|一般性授权|职权范围|董事名单|没收|未领取'
            r'|说明会|组织章程|豁免|董事会.{0,4}(会议)?.{0,2}(日期|通知|召开)|投票|表决结果|环境、社会|年报\d*$|^\d{4}[/\d]*年报|中期报告)',
    but='盈利警告|停牌|延迟|私有化|要约|辞任|补充公告|业绩(公布|公告)?$')
PAPERS_OF_A_DEAL = re.compile('(私有化|协议安排|要约|主要交易|非常重大|须予披露|关连交易|供股)')
HONG_KONG = (
    _rule('N', 0, '持续关连交易', but='主要交易|须予披露'),
    _rule('Q', 2, '年报.{0,4}补充公告|补充公告.{0,12}年报|更正公告|澄清'),
    _rule('B', 1, '本身股份之交易|股份回购|回购完成|回购计划|购回股份计划', but='授权'),
    _rule('U', 1, '全流通'),
    _rule('E', 2, '无法表示意见|保留意见|否定意见'),
    _rule('M', 1, '(债券|债务|境外|境内|业务|股权)重组|重组(方案|计划|支持)'),
    _rule('M', 1, '挂牌(转让|出售)|转让.{0,12}(股权|房地产|物业|权益)', less='进展'),
    _rule('O', 2, '(财务|营运|运营|经营|销售)数据|合同销售|未经审核.{0,8}(财务资料|财务数据)', but='业绩'),
    _rule('I', 2, '永久后偿|或有可转换证券|额外一级资本'),
)
NOT_RESULTS = '年报|报告书|说明会'
MORE_OF_A_DEAL = '补充公告|进展|最新资料'
HONG_KONG_BASE = (
    _rule('F', 1, '盈利警告|盈利预警|盈利预告|正面盈利|盈警|盈喜|预期亏损|业绩预告'),
    _rule('S', 1, '停牌|复牌|短暂停止|延迟(刊发|发表|公布)|除牌|取消上市'),
    _rule('A', 1, '(更换|变更|委任|辞任).{0,6}核数师|核数师.{0,6}(变更|辞任)'),
    _rule('M', 1, '清盘|呈请|债务重组|重组支持协议|协议安排|境外债务|无力偿债|违约', less=MORE_OF_A_DEAL),
    _rule('L', 1, '诉讼|仲裁|法律程序'),
    _rule('G', 1, '调查|证监会.{0,8}(谴责|处分|命令)|纪律|罚款'),
    _rule('M', 1, '(私有化|要约|收购守则)', less=r'规则3\.8|表格|寄发|延迟|规则22|每月|' + MORE_OF_A_DEAL),
    _rule('I', 1, '配售|供股|可转换债券|可换股|认购新股|发行新股|认购协议', but='一般授权.*股东周年大会', less='完成'),
    _rule('X', 1, '(首席财务官|财务总监|行政总裁|首席执行官|主席|总裁|董事总经理).{0,10}(变更|辞任|退任|调任|委任|退休)'
                  '|(变更|辞任|退任|委任|调任|退休).{0,10}(首席财务官|财务总监|行政总裁|首席执行官|主席|总裁|董事总经理)', but='委员会主席'),
    _rule('N', 0, '(全年|中期|年度|季度|季|个月).{0,4}(业绩|盈利)(公布|公告)?', also=NOT_RESULTS, but='报告|股息$'),
    _rule('R', 1, '(全年|中期|年度|季度|季|个月).{0,4}(业绩|盈利)(公布|公告)?', but='报告|股息$'),
)
HONG_KONG_LAST = (
    _rule('B', 1, '回购计划|股份回购|购回股份计划', but='授权'),
    _rule('M', 1, '出售|收购|须予披露|主要交易|合资|分拆', less=MORE_OF_A_DEAL),
)
# When no word of the title decides: the exchange's own headings, by the beginning of their code.
HEADINGS = (
    ('011001003009', 'F', 1), ('011001002024', 'A', 1), ('011001003003', 'S', 1), ('011001007018', 'S', 1), ('011001007014', 'S', 1),
    ('011001007019', 'M', 1), ('011001009007004', 'L', 1), ('011001007010', 'M', 1), ('011001007003', 'M', 1), ('011001007004', 'M', 1),
    ('011001006', 'M', 1), ('011001008020', 'I', 1), ('011001008016', 'I', 1), ('011001008015', 'I', 1), ('011001008011', 'I', 1),
    ('011001008001', 'B', 2), ('011001002019', 'X', 1), ('011001003016', 'D', 2), ('011001009007003', 'O', 2), ('011001009013', 'Q', 1),
    ('011001009007002', 'Q', 2), ('011001009007005', 'Q', 2),
)
NOT_OF_THE_SHARES = re.compile('(优先股|债券|票据)(继续|恢复)?.{0,2}(停牌|复牌|暂停买卖|恢复买卖|停止买卖)')
OF_THE_SHARES = re.compile('(?<!优先)股份|(?<!优先)股票|H股|普通股')


def _all_in(codes: Sequence[str], beginnings: Tuple[str, ...]) -> bool:
    return all(code.startswith(beginnings) for code in codes)


def _hong_kong(title: str, codes: Sequence[str]) -> Label:
    text = re.sub(r'\s+', '', title).replace('海外监察公告', FOREIGN_COPY)
    kind, level = _hong_kong_table(text, codes)
    if kind == 'S' and NOT_OF_THE_SHARES.search(text) and not OF_THE_SHARES.search(text):
        return 'S', 2                    # the preference shares, bonds or notes themselves stopped trading
    if kind == 'L' and re.search('接收法律程序文件|代理人', text):
        return NOTHING                   # who takes in writs is not a lawsuit
    return kind, level


def _hong_kong_table(text: str, codes: Sequence[str]) -> Label:
    if (not RESULTS_TYPES.isdisjoint(codes) and re.search('业绩|盈利|財務|财务', text)
            and not re.search('延迟|警告|预告|补充|澄清|估计|会议', text)):
        return 'R', 1
    found = _first(HONG_KONG_FIRST, text)
    if found:
        return found
    if any(code.startswith(RETURNS) for code in codes):
        return ('B', 3) if DAILY_RETURN in codes else NOTHING
    if _first((HONG_KONG_ASIDE,), text):
        return NOTHING
    body = OPENING.match(text)
    body = body.group(3) if body else text
    if text.startswith(FOREIGN_COPY):
        return _foreign_copy(text, body)
    for rule in HONG_KONG_SECOND:
        found = _first((rule,), text)
        if found:
            break
    if found:
        return ('M', 2) if rule is A_DEAL and _all_in(codes, PAPERS_BESIDE) else found
    kind, level = _hong_kong_base(text, body, codes)
    return ('Q', 2) if (kind, level) == ('Q', 1) else (kind, level)


def _foreign_copy(text: str, body: str) -> Label:
    """What a company told a mainland exchange, printed in Hong Kong: the mainland's rules for what stands behind the heading."""
    if re.search(r'规则第?13\.51', text):
        return 'Q', 2
    if len(body) < 4:
        return 'Q', 3                    # nothing to read
    found = _mainland_table(body)
    return found if found[1] else NOTHING


def _hong_kong_base(text: str, body: str, codes: Sequence[str]) -> Label:
    if re.search(r'规则第?13\.51', text):
        return 'Q', 2
    if _first((A_NOTICE_ONLY,), text):
        return NOTHING
    if codes and PAPERS_OF_A_DEAL.search(text) and _all_in(codes, PAPERS):
        return NOTHING if '持续关连' in text else ('M', 2)
    found = _first(HONG_KONG, text)
    if found:
        return found
    if _all_in(codes, MORE_PAPERS):
        return NOTHING
    found = _first(HONG_KONG_BASE, text)
    if found:
        return found
    if not RESULTS_TYPES.isdisjoint(codes):
        return NOTHING if re.search(NOT_RESULTS, text) else ('R', 1)
    found = _first(HONG_KONG_LAST, text)
    if found:
        return found
    kind, level = next(((kind, level) for beginning, kind, level in HEADINGS if any(code.startswith(beginning) for code in codes)),
                       NOTHING)
    if (kind, level) == ('M', 1) and re.search(MORE_OF_A_DEAL, text):
        return 'M', 2
    if (kind, level) == ('Q', 1) and len(body) >= 4:         # 内幕消息: what stands behind it may say more
        behind = _mainland_table(body)
        if behind[1] and behind[0] != 'Q':
            return behind
    return kind, level


# -- the United States ------------------------------------------------------------------------------------

NOT_STORED = re.compile(r'^(424B\w*|FWP|3|4|5|144)(/A)?$')
ITEMS = {                                                                 # of a form 8-K
    '2.02': ('R', 1), '4.01': ('A', 1), '4.02': ('E', 1), '1.03': ('M', 1), '2.01': ('M', 1), '2.05': ('E', 1), '2.06': ('E', 1),
    '3.01': ('S', 1), '5.01': ('M', 1), '5.02': ('X', 1), '1.01': ('C', 1), '1.02': ('C', 1), '1.05': ('Q', 1), '3.02': ('I', 1),
    '2.04': ('M', 1), '8.01': ('Q', 2), '7.01': ('Q', 2),
}
FORMS = {
    '10-K': ('R', 1), '10-Q': ('R', 1), '20-F': ('R', 1), '10-K/A': ('E', 1), '10-Q/A': ('E', 1), '20-F/A': ('E', 1), 'NT 10-K': ('S', 1),
    'NT 10-Q': ('S', 1), 'SC 13D': ('H', 1), 'SCHEDULE 13D': ('H', 1), 'SC 13D/A': ('H', 2), 'SCHEDULE 13D/A': ('H', 2),
    'S-4': ('M', 1), '425': ('M', 2), 'SC TO-I': ('B', 1), 'SC TO-T': ('M', 1), '25': ('S', 1),
}
STANDARD_6K = re.compile('^Report of foreign issuer', re.I)
RESULTS_6K = re.compile(r'\bresults\b|\breports\b.{0,40}\b(quarter|half|year)\b', re.I)
ITEM = re.compile(r'\d\.\d\d')
AMENDED = re.compile(r'^\[Amend\]', re.I)


def _leading_item(items: Iterable[str]) -> Optional[str]:
    """Of several items the first important one, else the first that is known at all."""
    known = [item for item in items if item in ITEMS]
    return min(known, key=lambda item: ITEMS[item][1]) if known else None


def _amended(form: str, title: str) -> str:
    return f'{form}/A' if form and AMENDED.match(title) and '/A' not in form else form


def form_of(names: Sequence[str], title: str) -> str:
    """The form of a US filing as it is stored and shown. The source names a form and its items one by one (``8-K``,
    ``8-K 2.02``, ``8-K 9.01``); kept are the form and the item that decides, ``8-K 2.02``. An amended one ends in ``/A``."""
    form = _amended(names[0], title)
    if not form.startswith('8-K'):
        return form
    items: List[str] = [item for name in names for item in ITEM.findall(name)]
    item = _leading_item(items + ITEM.findall(title))
    return form.split(' ')[0] + (f' {item}' if item else '')


def _united_states(title: str, form: str) -> Optional[Label]:
    form = form if form.startswith('8-K') else _amended(form, title)      # stored by the first rules it has no /A
    if NOT_STORED.match(form):
        return None
    if form.startswith('6-K'):           # only a title of its own says what the report holds
        return ('R', 1) if not STANDARD_6K.match(title) and RESULTS_6K.search(title) else ('Q', 2)
    if form.startswith('8-K'):
        item = _leading_item(ITEM.findall(form) + ITEM.findall(title))
        return ITEMS[item] if item else NOTHING
    if form.endswith('/A') and form not in FORMS:
        return (FORMS[form[:-2]][0], 2) if form[:-2] in FORMS else NOTHING
    return FORMS.get(form, NOTHING)


def classify(title: str, codes: Sequence[str], market: str, form: Optional[str] = None) -> Optional[Label]:
    """``(kind, level)`` of an announcement; ``None`` when it is not stored. ``title`` as the source gives it, ``form`` as
    ``form_of`` makes it (US only)."""
    if market == CN:
        return _mainland(title, frozenset(codes))
    if market == HK:
        return _hong_kong(title, tuple(codes))
    return _united_states(title, form or '')
