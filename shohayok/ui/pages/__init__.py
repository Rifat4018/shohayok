from .applink import ApplinkPage
from .ask import AskPage
from .business import PaymentsPage, SubscribersPage
from .earnings import EarningsPage
from .kagoj import KagojPage
from .logs import LogsPage
from .network import NetworkPage
from .overview import OverviewPage
from .porashona import PorashonaPage
from .riskmap import AlertsPage, RiskMapPage
from .ussd import UssdPage
from .agents import AgentsPage
from .automations import AutomationsPage
from .content import ContentPage
from .career import CareerPage
from .studio import StudioPage
from .prizes import PrizesPage

PAGES = {"overview": OverviewPage, "ask": AskPage, "studio": StudioPage, "career": CareerPage, "prizes": PrizesPage, "porashona": PorashonaPage, "kagoj": KagojPage,
         "riskmap": RiskMapPage, "alerts": AlertsPage, "network": NetworkPage, "subscribers": SubscribersPage,
         "payments": PaymentsPage, "agents": AgentsPage, "earnings": EarningsPage, "ussd": UssdPage,
         "automations": AutomationsPage, "content": ContentPage, "applink": ApplinkPage, "logs": LogsPage}
