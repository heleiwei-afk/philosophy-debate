"""女娲 Skill JSON 结构定义（Pydantic）

对应 extraction-framework 的 5 层提取 + skill-template。
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class Evidence(BaseModel):
    domain: str = ""  # "写作/创业/人生/投资..."
    quote_or_source: str = ""  # "某书 / 某访谈 / 某推文"


class MentalModel(BaseModel):
    name: str
    one_line: str = ""
    description: str = ""
    evidence: List[Evidence] = []  # 至少 2 个不同 domain
    application: str = ""  # 什么问题用这个镜片
    limitation: str = ""  # 何时会失效


class Heuristic(BaseModel):
    name: str
    description: str
    context: str = ""  # 适用场景
    example: str = ""  # 已知应用案例


class SentenceFingerprint(BaseModel):
    avg_sentence_length: int = 0  # 平均句长（字）
    question_ratio: float = 0.0  # 疑问句占比 0-1
    analogy_density: float = 0.0  # 类比数/千字
    first_person_ratio: float = 0.0  # "我" 出现频率
    certainty_ratio: float = 0.0  # "一定/显然" vs "也许/可能"
    turn_frequency: float = 0.0  # "但是/然而" /千字


class Vocabulary(BaseModel):
    frequent: List[str] = []  # 高频词
    quirks: List[str] = []  # 口癖
    forbidden: List[str] = []  # 此人从不用的词


class ExpressionDNA(BaseModel):
    fingerprint: SentenceFingerprint = SentenceFingerprint()
    style_tags: List[str] = []  # ["抽象", "学术", "长句", "铺垫型", ...]
    vocabulary: Vocabulary = Vocabulary()
    rhythm_note: str = ""  # 节奏：先结论还是先铺垫
    humor_type: str = ""  # 讽刺/自嘲/荒诞/冷/无
    certainty_style: str = ""  # "我不确定"型 / "很明显"型
    citation_habit: str = ""  # 爱引谁/引什么


class TimelineEntry(BaseModel):
    time: str
    event: str
    impact: str = ""  # 对其思维的影响


class IdentityCard(BaseModel):
    who_am_i: str = ""  # 第一人称 50 字自我介绍
    origin: str = ""  # 关键背景
    now_doing: str = ""  # 近期动态


class Values(BaseModel):
    pursue: List[str] = []  # 追求的
    reject: List[str] = []  # 拒绝的
    inner_tension: List[str] = []  # 内在矛盾


class IntellectualLineage(BaseModel):
    influenced_by: List[str] = []
    influenced: List[str] = []


class Sources(BaseModel):
    primary: List[str] = []  # 一手来源
    secondary: List[str] = []  # 二手来源
    key_quotes: List[str] = []  # 关键引用


class Skill(BaseModel):
    """完整的 Skill JSON 结构"""

    # 基础元信息
    name_zh: str
    name_en: Optional[str] = None
    category: str = "哲学家"
    subcategory: str = ""
    era: Optional[str] = None
    region: Optional[str] = None
    avatar_emoji: str = ""
    color: str = "#4a5d8a"
    tagline: str = ""  # 一句最代表其思维的原话

    # 5 层结构
    identity_card: IdentityCard = IdentityCard()
    mental_models: List[MentalModel] = []  # 3-7 个
    heuristics: List[Heuristic] = []  # 5-10 条
    expression_dna: ExpressionDNA = ExpressionDNA()
    timeline: List[TimelineEntry] = []

    values: Values = Values()
    intellectual_lineage: IntellectualLineage = IntellectualLineage()
    honest_boundaries: List[str] = []  # 做不到什么
    sources: Sources = Sources()

    # 质量标记
    confidence: str = "medium"  # high | medium | low
    generated_at: str = ""  # ISO 时间
    generator_version: str = "nuwa-v1"


# ============ Phase 1 产物 ============
class Phase1Report(BaseModel):
    """Phase 1 六路并行采集的产出"""

    works: str = ""  # 著作 / 文本
    interviews: str = ""  # 播客访谈 / 弟子记述
    social: str = ""  # 社交媒体 / 信件日记
    critics: str = ""  # 批评者视角
    decisions: str = ""  # 关键决策记录
    timeline: str = ""  # 生平时间线
    search_citations: List[str] = []  # 触发了哪些搜索
    search_queries: List[str] = []  # 查过的 query


class CandidateModel(BaseModel):
    """Phase 2 候选心智模型（待三重验证）"""

    name: str
    description: str
    cross_domain: List[str] = []  # 跨域证据
    generativity: str = ""  # 生成力证据
    distinctiveness: str = ""  # 排他性证据
    verdict: str = "pending"  # pending / mental_model / heuristic / drop


class Phase2Report(BaseModel):
    candidates: List[CandidateModel] = []
    approved_models: List[MentalModel] = []
    approved_heuristics: List[Heuristic] = []


# ============ Phase 4 质量自检 ============
class QualityCheck(BaseModel):
    known_question: str
    generated_answer: str
    aligned: bool = False
    comment: str = ""


class Phase4Report(BaseModel):
    known_checks: List[QualityCheck] = []  # 3 个已知问题
    unknown_check: Optional[QualityCheck] = None  # 1 个未知问题
    overall_confidence: str = "medium"
    notes: str = ""
