from abc import ABC

from .repositories import Repository
from .schemas import (
    AdmissionCoverageReport, AdmissionFeature, AdmissionHistoryResponse, AdmissionProgram, AdmissionRankTableResponse, AdmissionRecommendation, AdmissionRecommendationInput,
    AdmissionRecommendationResponse, AdmissionScoreLinesResponse, AdmissionsHubResponse, ProvincePolicy,
)
from .admission_coverage import build_admission_coverage_report
from .repositories import now


class ProvinceAdmissionPolicy(ABC):
    policy: ProvincePolicy
    reach_ratio: float
    safe_ratio: float
    maximum_ratio: float

    def validate_subjects(self, selected: set[str]) -> None:
        allowed = set(self.policy.selectable_subjects)
        if len(selected) != 3 or not selected.issubset(allowed):
            raise ValueError(f"{self.policy.name}须填写3门有效选考科目")

    def subjects_match(self, selected: set[str], program: AdmissionProgram) -> bool:
        required = set(program.required_subjects)
        if program.requirement_mode == "none" or not required:
            return True
        if program.requirement_mode == "all":
            return required.issubset(selected)
        return bool(required & selected)

    def classify(self, student_rank: int, historical_rank: int) -> str | None:
        ratio = student_rank / historical_rank
        if ratio <= self.safe_ratio:
            return "保"
        if ratio <= self.reach_ratio:
            return "稳"
        if ratio <= self.maximum_ratio:
            return "冲"
        return None


class ZhejiangAdmissionPolicy(ProvinceAdmissionPolicy):
    policy = ProvincePolicy(
        code="ZJ",
        name="浙江省",
        admission_year=2026,
        choice_unit="1所院校的1个专业（类）",
        max_choices=80,
        ranking_basis="普通类专业平行志愿以位次为核心参考，并先校验选考科目要求",
        selectable_subjects=["物理", "化学", "生物", "政治", "历史", "地理", "技术"],
        official_source_url="https://www.zjzs.net/art/2026/6/17/art_159_12390.html",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22



class ThreePlusOnePlusTwoAdmissionPolicy(ProvinceAdmissionPolicy):
    def validate_subjects(self, selected: set[str]) -> None:
        allowed = set(self.policy.selectable_subjects)
        first_choices = selected & {"物理", "历史"}
        second_choices = selected & {"化学", "生物", "政治", "地理"}
        if not selected.issubset(allowed) or len(first_choices) != 1 or len(second_choices) != 2 or len(selected) != 3:
            raise ValueError(f"{self.policy.name}选科须为物理/历史二选一，再从化学、生物、政治、地理中选两门")


class TraditionalArtsScienceAdmissionPolicy(ProvinceAdmissionPolicy):
    def validate_subjects(self, selected: set[str]) -> None:
        if len(selected) != 1 or not selected.issubset({"文科", "理科"}):
            raise ValueError(f"{self.policy.name}2026年普通类须选择文科或理科科类")


class GuangdongAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="GD",
        name="广东省",
        admission_year=2026,
        choice_unit="1个院校专业组（组内最多6个专业并可选择服从调剂）",
        max_choices=45,
        ranking_basis="普通类按物理、历史分别编制计划和投档，以院校专业组、选科要求及排位为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://eea.gd.gov.cn/attachment/0/579/579760/4709685.pdf",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class JiangsuAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="JS",
        name="江苏省",
        admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并设专业服从调剂）",
        max_choices=40,
        ranking_basis="普通类按物理、历史科目类分列，按分排序并依次检索院校专业组及选考科目要求",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.jseea.cn/webfile/index/index_zkxx/2026-07-25/7486762353556459520.html",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class ShandongAdmissionPolicy(ProvinceAdmissionPolicy):
    policy = ProvincePolicy(
        code="SD",
        name="山东省",
        admission_year=2026,
        choice_unit="1个“专业（专业类）+学校”",
        max_choices=96,
        ranking_basis="普通类常规批按位次优先、遵循志愿投档，并先校验专业选考科目要求",
        selectable_subjects=["物理", "化学", "生物", "政治", "历史", "地理"],
        official_source_url="https://www.sdzk.cn/NewsInfo.aspx?NewsID=7285",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class ShanxiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="SX",
        name="山西省",
        admission_year=2026,
        choice_unit="1个院校专业组（组内最多6个专业并可选择服从调剂）",
        max_choices=45,
        ranking_basis="普通类按物理、历史分别编制计划，依次检索院校专业组并校验选考科目要求",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://oa.sxjyksfw.cn/news/ptgk/20260725/n2026072530904134.html",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class HenanAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="HA",
        name="河南省",
        admission_year=2026,
        choice_unit="1个院校专业组（组内1—6个专业并可选择服从调剂）",
        max_choices=48,
        ranking_basis="普通本科批按物理、历史分别编制计划，以院校专业组、选科要求及位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.haeea.cn/a/202501/43452_db58ed70.shtml",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class HebeiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="HB",
        name="河北省",
        admission_year=2026,
        choice_unit="1个“专业（类）+学校”",
        max_choices=96,
        ranking_basis="普通本科批按物理、历史科目组合分别投档，以专业（类）、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260618/2293825993.html",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class BeijingAdmissionPolicy(ProvinceAdmissionPolicy):
    policy = ProvincePolicy(
        code="BJ",
        name="北京市",
        admission_year=2026,
        choice_unit="1个院校专业组（组内一般6个专业并可选择服从调剂）",
        max_choices=30,
        ranking_basis="本科普通批按分数优先、遵循志愿投档，并校验院校专业组的选考科目要求",
        selectable_subjects=["物理", "化学", "生物", "政治", "历史", "地理"],
        official_source_url="https://www.bjeea.cn/html/gkgz/tzgg/2026/0505/88114.html",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class ShanghaiAdmissionPolicy(ProvinceAdmissionPolicy):
    policy = ProvincePolicy(
        code="SH",
        name="上海市",
        admission_year=2026,
        choice_unit="1个院校专业组（组内最多4个专业并须填写愿否调剂）",
        max_choices=24,
        ranking_basis="本科普通批按高考总分排序，依次检索院校专业组并校验选考科目要求",
        selectable_subjects=["物理", "化学", "生物", "政治", "历史", "地理"],
        official_source_url="https://www.shmeea.edu.cn/page/02200/20260402/20155.html",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class TianjinAdmissionPolicy(ProvinceAdmissionPolicy):
    policy = ProvincePolicy(
        code="TJ",
        name="天津市",
        admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并设服从调剂志愿）",
        max_choices=50,
        ranking_basis="普通本科A阶段实行平行志愿，以院校专业组、选考科目和全市位次为核心参考",
        selectable_subjects=["物理", "化学", "生物", "政治", "历史", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260623/2293841403.html",
        status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class AnhuiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="AH", name="安徽省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="普通本科批按物理、历史科目类分列，以院校专业组、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202605/20260519/2293475207-8.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class FujianAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="FJ", name="福建省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=50,
        ranking_basis="普通类本科批按物理、历史科目类分列，以院校专业组、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.eeafj.cn/gkptgkgsgg/20260612/14670.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class HubeiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="HU", name="湖北省", admission_year=2026,
        choice_unit="1个院校专业组（组内不超过6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="本科普通批按物理、历史科目类分列，以院校专业组、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://jyt.hubei.gov.cn/bmdt/ztzl/gxzs/xxgk/ywgg/202607/t20260730_5986035.shtml", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class HunanAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="HN", name="湖南省", admission_year=2026,
        choice_unit="1个院校专业组（组内不超过6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="本科批按物理、历史科目类分列，以院校专业组、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://jyt.hunan.gov.cn/jyt/sjyt/hnsjyksy/web/ksyzkzx/202606/t20260616_34004507.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class JiangxiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="JX", name="江西省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="本科批按物理、历史科目组分列，以院校专业组、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.jxeea.cn/jxsjyksy/gsgg91/content/content_2079987024445218816.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class LiaoningAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="LN", name="辽宁省", admission_year=2026,
        choice_unit="1个“专业+学校”", max_choices=112,
        ranking_basis="本科批按物理、历史学科类分列，以专业选科要求和省内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202603/20260304/2293449167.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class SichuanAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="SC", name="四川省", admission_year=2026,
        choice_unit="1个院校专业组（组内1—6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="本科批B段按物理、历史科目组合分列，以院校专业组、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.sceea.cn/Html/202604/Newsdetail_4767.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class ShaanxiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="SN", name="陕西省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="本科批按物理、历史科目类分列，以院校专业组、选科要求和位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260610/2293720689.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class JilinAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="JL", name="吉林省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=50,
        ranking_basis="本科批按物理、历史学科类分列，以院校专业组、选科要求和省内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.jleea.com.cn/site1/xiangqingye/202704/", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class HeilongjiangAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="HL", name="黑龙江省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="普通本科批按物理、历史科目类分列，以院校专业组、选科要求和省内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.hlj.gov.cn/hlj/c107857/202604/c00_31936434.shtml", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class YunnanAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="YN", name="云南省", admission_year=2026,
        choice_unit="1个院校专业组（组内10个专业并可选择服从调剂）", max_choices=40,
        ranking_basis="本科批按物理、历史科目组合分列，以院校专业组、选科要求和省内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260626/2293847810.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class GuizhouAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="GZ", name="贵州省", admission_year=2026,
        choice_unit="1个专业（类）+1个院校", max_choices=96,
        ranking_basis="本科批按物理、历史科目组合分列，以专业选科要求和省内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260626/2293847321.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class GuangxiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="GX", name="广西壮族自治区", admission_year=2026,
        choice_unit="1个院校专业组（组内20个专业并可选择服从调剂）", max_choices=40,
        ranking_basis="本科普通批按物理、历史首选科目分列，以院校专业组、选科要求和区内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260626/2293847304.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class ChongqingAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="CQ", name="重庆市", admission_year=2026,
        choice_unit="1个专业（类）+1个学校", max_choices=96,
        ranking_basis="本科批按物理、历史科目组合分列，以专业选科要求和市内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://jw.cq.gov.cn/zwgk/zfxxgkml/zcwj/gfxwj/202604/t20260430_15650419.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class HainanAdmissionPolicy(ProvinceAdmissionPolicy):
    policy = ProvincePolicy(
        code="HI", name="海南省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=30,
        ranking_basis="本科普通批以院校专业组、选考科目要求和省内位次为核心参考",
        selectable_subjects=["物理", "化学", "生物", "政治", "历史", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202605/20260529/2293505726-10.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class GansuAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="GS", name="甘肃省", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="本科批按物理、历史科目组合分列，以院校专业组、选科要求和省内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://zwfw.gansu.gov.cn/jingtai/zczx/tzgg/art/2026/art_4edaa488c87e4772addbac3f7f023983.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class QinghaiAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="QH", name="青海省", admission_year=2026,
        choice_unit="1个专业（类）+1个院校", max_choices=96,
        ranking_basis="本科批次按物理、历史科目组合分列，以专业选科要求和省内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260617/2293823401-5.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class NingxiaAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="NX", name="宁夏回族自治区", admission_year=2026,
        choice_unit="1个院校专业组（组内6个专业并可选择服从调剂）", max_choices=45,
        ranking_basis="本科批B段按物理、历史科目组合分列，以院校专业组、选科要求和区内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://jyt.nx.gov.cn/xwdt/tzgg/202501/t20250123_4802410.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class XizangAdmissionPolicy(TraditionalArtsScienceAdmissionPolicy):
    policy = ProvincePolicy(
        code="XZ", name="西藏自治区", admission_year=2026,
        choice_unit="1个院校志愿（每校4个专业并可选择专业服从调剂）", max_choices=10,
        ranking_basis="普通类按文史、理工科类分列，以科类、区内位次和院校专业要求为核心参考",
        selectable_subjects=["文科", "理科"],
        official_source_url="https://jyj.lasa.gov.cn/jiaoyuju/tggs/202606/c98ca43fa68d439483cd5025df979248.shtml", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class InnerMongoliaAdmissionPolicy(ThreePlusOnePlusTwoAdmissionPolicy):
    policy = ProvincePolicy(
        code="NM", name="内蒙古自治区", admission_year=2026,
        choice_unit="1个院校专业组（组内12个专业并可选择服从调剂）", max_choices=60,
        ranking_basis="本科批按物理、历史首选科目分列，以院校专业组、选科要求和区内位次为核心参考",
        selectable_subjects=["物理", "历史", "化学", "生物", "政治", "地理"],
        official_source_url="https://www.nm.zsks.cn/ztzl/pagkpt/zcgd/202606/t20260604_46401.html", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


class XinjiangAdmissionPolicy(TraditionalArtsScienceAdmissionPolicy):
    policy = ProvincePolicy(
        code="XJ", name="新疆维吾尔自治区", admission_year=2026,
        choice_unit="1个院校志愿（每校6个专业）", max_choices=18,
        ranking_basis="普通类本科一、二批按文史、理工科类分列，以科类、区内位次和院校专业要求为核心参考",
        selectable_subjects=["文科", "理科"],
        official_source_url="https://www.xjzk.gov.cn/c/2026-05-06/495190.shtml", status="pilot",
    )
    safe_ratio = 0.88
    reach_ratio = 1.06
    maximum_ratio = 1.22


PROVINCE_POLICIES: dict[str, ProvinceAdmissionPolicy] = {
    "ZJ": ZhejiangAdmissionPolicy(),
    "GD": GuangdongAdmissionPolicy(),
    "JS": JiangsuAdmissionPolicy(),
    "SD": ShandongAdmissionPolicy(),
    "SX": ShanxiAdmissionPolicy(),
    "HA": HenanAdmissionPolicy(),
    "HB": HebeiAdmissionPolicy(),
    "BJ": BeijingAdmissionPolicy(),
    "SH": ShanghaiAdmissionPolicy(),
    "TJ": TianjinAdmissionPolicy(),
    "AH": AnhuiAdmissionPolicy(),
    "FJ": FujianAdmissionPolicy(),
    "HU": HubeiAdmissionPolicy(),
    "HN": HunanAdmissionPolicy(),
    "JX": JiangxiAdmissionPolicy(),
    "LN": LiaoningAdmissionPolicy(),
    "SC": SichuanAdmissionPolicy(),
    "SN": ShaanxiAdmissionPolicy(),
    "JL": JilinAdmissionPolicy(),
    "HL": HeilongjiangAdmissionPolicy(),
    "YN": YunnanAdmissionPolicy(),
    "GZ": GuizhouAdmissionPolicy(),
    "GX": GuangxiAdmissionPolicy(),
    "CQ": ChongqingAdmissionPolicy(),
    "HI": HainanAdmissionPolicy(),
    "GS": GansuAdmissionPolicy(),
    "QH": QinghaiAdmissionPolicy(),
    "NX": NingxiaAdmissionPolicy(),
    "XZ": XizangAdmissionPolicy(),
    "NM": InnerMongoliaAdmissionPolicy(),
    "XJ": XinjiangAdmissionPolicy(),
}


def public_policy(adapter: ProvinceAdmissionPolicy) -> ProvincePolicy:
    if isinstance(adapter, TraditionalArtsScienceAdmissionPolicy):
        mode = "arts_science"
    elif isinstance(adapter, ThreePlusOnePlusTwoAdmissionPolicy):
        mode = "three_plus_one_plus_two"
    else:
        mode = "three_plus_three"
    return adapter.policy.model_copy(update={"subject_selection_mode": mode})

ADMISSION_FEATURES = [
    AdmissionFeature(key="universities", title="查大学", description="院校目录与专业计划", icon="school", group="catalog", status="active"),
    AdmissionFeature(key="majors", title="查专业", description="专业、选科与院校", icon="book", group="catalog", status="active"),
    AdmissionFeature(key="employment", title="查就业", description="等待权威就业数据", icon="briefcase", group="catalog", status="planned"),
    AdmissionFeature(key="early_batch", title="提前批", description="政策与报考提醒", icon="calendar", group="special", status="official_reference", category_filter="志愿填报"),
    AdmissionFeature(key="rank", title="位次查询", description="按位次生成候选池", icon="trending-up", group="planning", status="active"),
    AdmissionFeature(key="batch_lines", title="批次线", description="官方分数线入口", icon="stats-chart", group="planning", status="official_reference", category_filter="浙江"),
    AdmissionFeature(key="data_coverage", title="数据体检", description="全国覆盖与缺口审计", icon="analytics", group="planning", status="active"),
    AdmissionFeature(key="subjects", title="选科助手", description="校验专业选科要求", icon="checkbox", group="planning", status="active"),
    AdmissionFeature(key="major_fit", title="专业定位", description="兴趣能力测评待建设", icon="locate", group="planning", status="planned"),
    AdmissionFeature(key="strong_base", title="强基计划", description="简章与报考流程", icon="ribbon", group="special", status="official_reference", category_filter="强基计划"),
    AdmissionFeature(key="military", title="军警校", description="政审面试体检资讯", icon="shield", group="special", status="official_reference", category_filter="军警校"),
]

BASE_ADMISSION_CATEGORIES = [
    "全部", "大事件", "热门", "志愿填报", "军警校", "强基计划", "综合评价",
    "专项计划", "三大招飞", "选科", "高职提前", "竞赛", "家庭教育",
]


def region_short_name(policy: ProvincePolicy) -> str:
    return (
        policy.name.removesuffix("壮族自治区").removesuffix("回族自治区")
        .removesuffix("维吾尔自治区").removesuffix("自治区")
        .removesuffix("省").removesuffix("市")
    )


def province_categories(policy: ProvincePolicy) -> list[str]:
    province_name = region_short_name(policy)
    return [*BASE_ADMISSION_CATEGORIES[:3], province_name, *BASE_ADMISSION_CATEGORIES[3:]]


def province_features(policy: ProvincePolicy) -> list[AdmissionFeature]:
    province_name = region_short_name(policy)
    score_line_descriptions = {
        "ZJ": "近三年官方普通类分段线",
        "HA": "2025普通类官方批次线",
        "JL": "2026普通类官方批次线",
        "SC": "2026普通类官方批次线",
        "XZ": "2026普通生源官方批次线",
    }
    return [
        feature.model_copy(update={
            "category_filter": None if policy.code in score_line_descriptions else province_name,
            "description": score_line_descriptions.get(policy.code, feature.description),
            "status": "active" if policy.code in score_line_descriptions else feature.status,
        }) if feature.key == "batch_lines" else feature
        for feature in ADMISSION_FEATURES
    ]


class AdmissionsService:
    def __init__(self, repository: Repository):
        self.repository = repository

    def list_policies(self) -> list[ProvincePolicy]:
        return [public_policy(adapter) for adapter in PROVINCE_POLICIES.values()]

    def coverage(self) -> AdmissionCoverageReport:
        return build_admission_coverage_report(self.list_policies())

    async def hub(self, province_code: str = "ZJ", category: str = "全部", limit: int = 30) -> AdmissionsHubResponse:
        adapter = self._policy(province_code)
        categories = province_categories(adapter.policy)
        if category not in categories:
            raise LookupError("资讯频道不存在")
        articles = await self.repository.list_admission_articles(adapter.policy.code, category, limit)
        return AdmissionsHubResponse(
            policy=public_policy(adapter), features=province_features(adapter.policy),
            categories=categories, articles=articles,
        )

    async def list_programs(
        self, province_code: str, admission_year: int | None = None,
        keyword: str | None = None, limit: int = 100,
    ) -> list[AdmissionProgram]:
        adapter = self._policy(province_code)
        return await self.repository.list_admission_programs(
            adapter.policy.code, admission_year or adapter.policy.admission_year,
            keyword or "", limit,
        )

    async def history(
        self, province_code: str, keyword: str = "", admission_year: int | None = None,
        batch: str = "", target_rank: int | None = None, limit: int = 30,
    ):
        adapter = self._policy(province_code)
        effective_rank = None if adapter.policy.code in {"JS", "BJ", "SH", "LN", "HN", "GX", "HU", "HB", "HL", "HI", "SX", "CQ", "NM", "XJ", "TJ", "NX", "GS", "QH", "YN", "FJ"} else target_rank
        results, total = await self.repository.list_admission_history(
            adapter.policy.code, keyword, admission_year, batch, effective_rank, limit,
        )
        sources = await self.repository.list_admission_sources(adapter.policy.code)
        years = sorted({source.admission_year for source in sources}, reverse=True)
        notices = {
            "JS": "数据来自江苏省教育考试院普通类本科批次平行志愿投档表。江苏官方表不直接发布投档最低位次，本页展示最低分和同分排序项；历史投档线仅供趋势参考，不等于下一年度录取概率。",
            "SD": "数据来自山东省教育招生考试院普通类常规批第1次志愿投档表。官方主要发布最低位次，2026年表不再提供投档计划数；“前50”等区间按官方原文展示，不作为精确位次参与筛选。",
            "BJ": "数据来自北京教育考试院本科普通批录取投档线。官方表不直接发布最低位次，本页展示专业组选科要求、投档分和同分科目；历史投档线不等于下一年度录取概率。",
            "SH": "数据来自上海市教育考试院本科普通批院校专业组投档分数线。官方不公布580分及以上专业组的精确分数，也不直接发布最低位次；本页严格保留官方原文口径。",
            "LN": "数据来自辽宁招生考试之窗普通类本科批投档最低分表。官方按历史、物理学科类发布专业投档分和七项同分排序数据，但不直接发布最低位次；同分排序项全为0的记录按官方注释显示为“无投档考生”。",
            "HN": "数据来自湖南省教育考试院普通高校招生本科批（普通类）第一次投档分数线。官方按历史、物理科类发布院校专业组投档分和七项同分排序数据，但不直接发布最低位次；投档线为空表示该院校专业组线上生源不足。",
            "GX": "数据来自广西招生考试院本科普通批院校专业组投档最低分数线。官方按首选历史、首选物理科目组发布院校专业组投档分，但不直接发布最低位次；投档最低分为空表示无出档考生。",
            "JX": "数据来自江西省教育考试院本科投档情况统计表，保留历史类、物理类院校专业组的投档分和最低投档排名。2024—2025为完整本科投档表；2026当前仅公布本科缺额院校专业组首次投档范围，请勿将其视为完整本科批名单。",
            "HU": "数据来自湖北省教育厅、省招办发布的本科普通批投档线。官方按首选历史、首选物理发布院校专业组投档分和七项同分排序数据，但不直接发布最低位次；投档最低分为空表示无出档考生。2025完整表使用固定哈希的 HTTPS 镜像，并保留官方发布页供追溯。",
            "HB": "数据来自河北省教育考试院本科批平行志愿投档情况统计。官方按历史、物理科目组合发布院校和专业投档最低分及七项同分排序数据，但不直接发布最低位次；投档最低分为空表示控制线上无合格生源。历史投档线仅供趋势参考，不等于下一年度录取概率。",
            "HL": "数据来自黑龙江省招生考试院普通本科批平行志愿投档分数线。官方按历史类、物理类发布院校专业组投档分和六项同分排序数据，但不直接发布最低位次；投档分为空表示该院校专业组未产生投档分。历史投档线仅供趋势参考，不等于下一年度录取概率。",
            "HI": "数据来自海南省考试局本科普通批平行志愿院校专业组投档分数线。官方发布院校专业组代码、科目要求代码和投档分，但不直接发布最低位次；本页保留官方科目要求原始代码，具体含义以来源页说明为准。历史投档线仅供趋势参考，不等于下一年度录取概率。",
            "SX": "数据来自山西省招生考试管理中心2025—2026普通本科批院校专业组投档最低分。官方最低分小数部分依次保留语数之和、语数最高分和外语成绩，但不直接发布最低位次；空白最低分表示该专业组未投档。历史投档线仅供趋势参考，不等于下一年度录取概率。",
            "GZ": "数据来自贵州省招生考试院2024—2026普通类本科批平行志愿投档情况。官方按专业公布计划数（2025）、投档人数、最低分和最低位次，并区分一般统考生、专项计划、民族班、预科等招考类型；空白处表示无投档考生。历史投档数据仅供趋势参考，不等于下一年度录取概率。",
            "CQ": "数据来自重庆市教育考试院2026年本科批历史、物理平行志愿招生信息表。官方按专业发布投档最低分及语数之和、语数最高、外语、首选科目四项同分排序，但不直接发布最低位次；历史投档数据仅供趋势参考，不等于下一年度录取概率。",
            "NM": "数据来自内蒙古自治区教育考试院2025年普通高考本科批第一次投档最高分最低分。官方按院校专业组发布最高分、最低分、投档人数及七项同分排序，但不直接发布最低位次，并区分普通类、民族班和专项类；历史投档数据仅供趋势参考，不等于下一年度录取概率。",
            "SN": "数据来自陕西省教育考试院、陕西招生考试信息网2024年本科一批最终模拟/正式投档情况统计表。官方按文史、理工发布院校计划数、投档人数、最低分和最低位次；零投档院校按原表显示为“无投档考生”。历史投档数据仅供趋势参考，不等于下一年度录取概率。",
            "XJ": "数据来自新疆教育考试院2026年普通类本科一、二批次平行志愿院校投档分数统计。官方按文史、理工发布院校计划数、投档人数、最高分、最低投档排序分和三项单科排序分，但不直接发布最低位次；零投档院校按原表显示为“无投档考生”。历史投档数据仅供趋势参考，不等于下一年度录取概率。",
            "TJ": "数据来自天津市教育招生考试院2024年普通类本科批次A阶段院校专业组平行志愿录取最低分。原附件不直接发布最低位次；30个高分专业组严格保留官方“674分及以上”原文，2条空投档行和退档附注不伪造成录取最低分。历史数据仅供趋势参考，不等于下一年度录取概率。",
            "NX": "数据来自宁夏教育考试院2025年普通高校招生本科批B段历史类、物理类投档线。官方发布院校专业组最低分和六项同分排序，但不直接发布最低位次；国家专项计划、地方专项计划、预科、民族班等入口按原专业组名称保留，使用时须核对报考资格。历史数据仅供趋势参考，不等于下一年度录取概率。",
            "GS": "数据来自甘肃省教育考试院2024年普通高校招生本科批（C段）历史类、物理类平行志愿投档最低分。官方表不直接发布最低位次，本页保留投档最低分、不含政策性照顾加分总分及七项同分排序。甘肃自2025年起仅向考生本人和在甘招生高校提供投档信息，因此当前公开数据只覆盖2024年；历史数据仅供趋势参考，不等于下一年度录取概率。",
            "AH": "数据来自安徽省教育厅、安徽省教育招生考试院2024年普通本科批院校投档分数及名次。官方按历史、物理科目组合发布院校专业组、投档人数、最低分和最低分名次；当前仅覆盖2024年已核验来源，支持位次窗口查询。原公开页作为权威来源保留追溯，导入使用固定哈希的 HTTPS PDF 镜像。历史数据仅供趋势参考，不等于下一年度录取概率。",
            "QH": "数据来自青海省教育招生考试院2024年本科一段批次H段招生院校投档情况公告。官方按文史、理工及普通班、民族班、预科等计划类型发布投档人数、最高分和最低分，但不直接发布最低位次；页面保留官方小数形式投档成绩原值，使用时须核对对应计划类型资格。当前仅覆盖2024年已核验公开来源，历史数据仅供趋势参考，不等于下一年度录取概率。",
            "YN": "数据来自云南省招生考试院2024年7月23日至30日六份普通高校招生录取日报，覆盖一本、一本预科以及日报内的国家专项批、地方专项批。官方按文史、理工发布录取人数、最高分、原始志愿及最多三轮征集最低分；页面以各轮公开最低分中的最低值供分数查询，并完整保留各轮原文。官方未发布最低位次，因此忽略位次窗口。当前仅代表已核验日报范围，不等于完整本科批或下一年度录取概率。",
            "FJ": "数据来自福建省教育考试院2026年普通类本科批常规志愿院校专业组投档最低分表，覆盖历史科目组和物理科目组。官方附件为扫描PDF，本项目固定ZIP与内部PDF哈希、逐页表格结构和行数，并通过单元格复核OCR结果；官方未发布最低位次，因此忽略位次窗口。历史投档数据仅供趋势参考，不等于下一年度录取概率。",
        }
        notice = notices.get(
            adapter.policy.code,
            "数据来自省级教育考试院公开投档表；位次为空表示该记录本轮投档人数未满。历史投档线仅供趋势参考，不等于下一年度录取概率。",
        )
        return AdmissionHistoryResponse(
            province_code=adapter.policy.code,
            years=years,
            total=total,
            notice=notice,
            sources=sources,
            results=results,
        )

    async def score_lines(self, province_code: str, admission_year: int | None = None) -> AdmissionScoreLinesResponse:
        adapter = self._policy(province_code)
        sources, lines = await self.repository.list_admission_score_lines(adapter.policy.code, admission_year)
        years = sorted({source.admission_year for source in sources}, reverse=True)
        notices = {
            "ZJ": "数据来自浙江省教育考试院公开的普通高校招生各类别分数线。分段线和特殊类型招生控制线用途不同，均不代表具体院校或专业的录取分数。",
            "HA": "批次线为河南省教育考试院公布的2025年普通类控制线；投档历史为河南省招生办公室发布的2021年本科一批文理科院校平行投档总分。历史表属于旧高考院校口径，不代表具体院校在2025新高考中的院校专业组或专业录取分。",
            "JL": "数据来自吉林省教育考试院2026年本、专科各科类录取最低控制分数线公告；当前仅结构化普通类和特殊类型控制线，不代表具体院校或专业组的投档分数。",
            "SC": "批次线来自四川省教育考试院2026年公告；投档历史为考试院官方公开的2024年本科一批文理科院校调档线。历史表属于旧高考院校口径，不代表具体院校在2026新高考中的院校专业组或专业录取分。",
            "XZ": "数据来自拉萨市委官方信息发布页面，正文注明分数线由西藏自治区教育厅发布；当前结构化普通生源文史、理工类A类与B类考生本科一批、本科二批和专科批控制线，不代表具体院校或专业的投档分数。",
        }
        notice = notices.get(
            adapter.policy.code,
            f"{adapter.policy.name}结构化官方批次线尚未接入，请以当地教育考试院当年公告为准。",
        )
        return AdmissionScoreLinesResponse(
            province_code=adapter.policy.code, years=years, notice=notice, sources=sources, lines=lines,
        )

    async def rank_table(self, province_code: str, admission_year: int | None = None, candidate_category: str = "", score: int | None = None, limit: int = 1000) -> AdmissionRankTableResponse:
        adapter = self._policy(province_code)
        sources, entries = await self.repository.list_admission_rank_table(
            adapter.policy.code, admission_year, candidate_category, score, limit,
        )
        years = sorted({source.admission_year for source in sources}, reverse=True)
        notices = {
            "ZJ": "浙江普通类总分一分一段表；累计人数可用于估算同分位次区间，不代表录取概率。",
            "SD": "山东夏季高考文化成绩一分一段表的全体考生口径；选科要求仍须结合招生计划单独校验。",
        }
        return AdmissionRankTableResponse(
            province_code=adapter.policy.code,
            years=years,
            notice=notices.get(adapter.policy.code, "当前地区尚未接入经过核验的一分一段表。"),
            sources=sources,
            entries=entries,
        )

    async def recommend(self, data: AdmissionRecommendationInput) -> AdmissionRecommendationResponse:
        adapter = self._policy(data.province_code)
        year = data.admission_year or adapter.policy.admission_year
        programs = await self.repository.list_admission_programs(
            adapter.policy.code, year, data.keyword or "", 500,
        )
        selected = set(data.selected_subjects)
        adapter.validate_subjects(selected)
        recommendations: list[AdmissionRecommendation] = []
        for program in programs:
            if not adapter.subjects_match(selected, program) or program.min_rank is None:
                continue
            category = adapter.classify(data.rank, program.min_rank)
            if category is None:
                continue
            rank_gap = program.min_rank - data.rank
            requirement = "不限选考科目" if not program.required_subjects else f"要求{'、'.join(program.required_subjects)}"
            rationale = f"参考位次 {program.min_rank}，与你当前位次相差 {abs(rank_gap)}；{requirement}。"
            recommendations.append(AdmissionRecommendation(
                category=category, rank_gap=rank_gap, rationale=rationale, program=program,
            ))
        order = {"冲": 0, "稳": 1, "保": 2}
        recommendations.sort(key=lambda item: (order[item.category], abs(item.rank_gap), item.program.university_name))
        return AdmissionRecommendationResponse(
            policy=public_policy(adapter), student_rank=data.rank, score=data.score,
            selected_subjects=data.selected_subjects,
            data_notice=f"当前{adapter.policy.name}试点使用功能演示数据，只用于验证筛选与冲稳保流程，不构成真实报考建议。",
            generated_at=now(), recommendations=recommendations[:data.limit],
        )

    @staticmethod
    def _policy(province_code: str) -> ProvinceAdmissionPolicy:
        adapter = PROVINCE_POLICIES.get(province_code.upper())
        if not adapter:
            raise LookupError("该省份尚未开放试点")
        return adapter
