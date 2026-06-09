"""12 个内置 skill 的统一注册入口。"""
from .analyze_transferability import AnalyzeTransferabilitySkill
from .chat_only import ChatOnlySkill
from .get_sample_info import GetSampleInfoSkill
from .get_species_info import GetSpeciesInfoSkill
from .navigate_genome_browser import NavigateGenomeBrowserSkill
from .query_genotyping import QueryGenotypingSkill
from .run_blast import RunBlastSkill
from .run_de_analysis import RunDeAnalysisSkill
from .run_network_analysis import RunNetworkAnalysisSkill
from .run_synteny_analysis import RunSyntenyAnalysisSkill
from .search_gene import SearchGeneSkill
from .search_ssr import SearchSsrSkill

BUILTIN_SKILLS = [
    RunBlastSkill(),
    SearchSsrSkill(),
    RunDeAnalysisSkill(),
    NavigateGenomeBrowserSkill(),
    SearchGeneSkill(),
    GetSpeciesInfoSkill(),
    GetSampleInfoSkill(),
    RunSyntenyAnalysisSkill(),
    RunNetworkAnalysisSkill(),
    QueryGenotypingSkill(),
    AnalyzeTransferabilitySkill(),
    ChatOnlySkill(),
]
