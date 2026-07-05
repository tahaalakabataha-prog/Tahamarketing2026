from typing import Dict, List

from .task_models import CapabilityDefinition


class CapabilityMapper:
    def __init__(self):
        self._capabilities = self._build_registry()

    def _build_registry(self) -> Dict[str, CapabilityDefinition]:
        definitions = [
            CapabilityDefinition(
                capability_id="customer_intelligence",
                service_plugin_key="customer",
                default_operation="customer.analyze",
                supported_intents=["customer_analysis"],
                execution_order=100,
                description="Customer understanding and service recommendation capability.",
            ),
            CapabilityDefinition(
                capability_id="market_intelligence",
                service_plugin_key="market",
                default_operation="market.analyze",
                supported_intents=["market_analysis"],
                execution_order=120,
                description="General market intelligence capability.",
            ),
            CapabilityDefinition(
                capability_id="market_opportunity_intelligence",
                service_plugin_key="market",
                default_operation="market.opportunities",
                supported_intents=["market_opportunities"],
                execution_order=121,
                description="Market opportunities detection capability.",
            ),
            CapabilityDefinition(
                capability_id="competitor_intelligence",
                service_plugin_key="market",
                default_operation="market.competitors",
                supported_intents=["market_competitors"],
                execution_order=122,
                description="Competitor analysis capability.",
            ),
            CapabilityDefinition(
                capability_id="seasonality_intelligence",
                service_plugin_key="market",
                default_operation="market.seasonality",
                supported_intents=["market_seasonality"],
                execution_order=123,
                description="Seasonality and timing capability.",
            ),
            CapabilityDefinition(
                capability_id="market_pricing_intelligence",
                service_plugin_key="market",
                default_operation="market.pricing",
                supported_intents=["market_pricing"],
                execution_order=124,
                description="Market-linked pricing capability.",
            ),
            CapabilityDefinition(
                capability_id="recommendation_intelligence",
                service_plugin_key="recommendation",
                default_operation="recommendations.generate",
                supported_intents=["recommendation_generate"],
                dependencies=["customer_intelligence", "market_intelligence"],
                execution_order=140,
                description="Unified operational recommendation capability.",
            ),
            CapabilityDefinition(
                capability_id="recommendation_services_intelligence",
                service_plugin_key="recommendation",
                default_operation="recommendations.services",
                supported_intents=["recommendation_services"],
                dependencies=["customer_intelligence", "market_intelligence"],
                execution_order=141,
                description="Service recommendation capability.",
            ),
            CapabilityDefinition(
                capability_id="recommendation_campaign_intelligence",
                service_plugin_key="recommendation",
                default_operation="recommendations.campaign",
                supported_intents=["recommendation_campaign"],
                dependencies=["customer_intelligence", "market_intelligence"],
                execution_order=142,
                description="Campaign recommendation capability.",
            ),
            CapabilityDefinition(
                capability_id="recommendation_pricing_intelligence",
                service_plugin_key="recommendation",
                default_operation="recommendations.pricing",
                supported_intents=["recommendation_pricing"],
                dependencies=["customer_intelligence", "market_pricing_intelligence"],
                execution_order=143,
                description="Pricing recommendation capability.",
            ),
            CapabilityDefinition(
                capability_id="recommendation_next_actions_intelligence",
                service_plugin_key="recommendation",
                default_operation="recommendations.next_actions",
                supported_intents=["recommendation_next_actions"],
                dependencies=["customer_intelligence", "market_intelligence"],
                execution_order=144,
                description="Next-actions recommendation capability.",
            ),
            CapabilityDefinition(
                capability_id="sales_intelligence",
                service_plugin_key="sales",
                default_operation="sales.analyze",
                supported_intents=["sales_intelligence"],
                dependencies=["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                execution_order=150,
                description="Sales growth planning and deal advancement capability.",
            ),
            CapabilityDefinition(
                capability_id="campaign_intelligence",
                service_plugin_key="campaign",
                default_operation="campaign.analyze",
                supported_intents=["campaign_intelligence"],
                dependencies=["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                execution_order=151,
                description="Campaign growth planning capability.",
            ),
            CapabilityDefinition(
                capability_id="content_intelligence",
                service_plugin_key="content",
                default_operation="content.analyze",
                supported_intents=["content_intelligence"],
                dependencies=["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                execution_order=152,
                description="Content growth planning capability.",
            ),
            CapabilityDefinition(
                capability_id="growth_intelligence",
                service_plugin_key="growth",
                default_operation="growth.execute",
                supported_intents=["growth_execute"],
                dependencies=[
                    "customer_intelligence",
                    "market_intelligence",
                    "recommendation_intelligence",
                    "sales_intelligence",
                    "campaign_intelligence",
                    "content_intelligence",
                ],
                execution_order=160,
                description="Unified growth workflow capability.",
            ),
        ]
        return {definition.capability_id: definition for definition in definitions}

    def list_capabilities(self) -> List[CapabilityDefinition]:
        return list(self._capabilities.values())

    def get_by_id(self, capability_id: str) -> CapabilityDefinition | None:
        return self._capabilities.get(capability_id)

    def get_for_intent(self, intent: str) -> List[CapabilityDefinition]:
        return sorted(
            [definition for definition in self._capabilities.values() if intent in definition.supported_intents],
            key=lambda item: item.execution_order,
        )
