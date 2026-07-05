from typing import Dict, List, Optional

from .process_models import FailureStrategy, ProcessDefinition, SuccessCriteria


class ProcessRegistry:
    def __init__(self):
        self._processes = self._build_registry()

    def _build_registry(self) -> Dict[str, ProcessDefinition]:
        definitions = [
            ProcessDefinition(
                process_id="customer_analysis_process",
                name="Customer Analysis Process",
                description="Executes customer analysis capability as a standalone business process.",
                required_capabilities=["customer_intelligence"],
                execution_sequence=["customer_intelligence"],
                dependencies={"customer_intelligence": []},
                success_criteria=SuccessCriteria(required_outputs=["customer"], minimum_steps=1),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Customer analysis is required."),
            ),
            ProcessDefinition(
                process_id="market_analysis_process",
                name="Market Analysis Process",
                description="Executes market intelligence as a standalone business process.",
                required_capabilities=["market_intelligence"],
                execution_sequence=["market_intelligence"],
                dependencies={"market_intelligence": []},
                success_criteria=SuccessCriteria(required_outputs=["market"], minimum_steps=1),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Market analysis is required."),
            ),
            ProcessDefinition(
                process_id="recommendation_process",
                name="Recommendation Process",
                description="Runs prerequisite customer and market capabilities before unified recommendation capability.",
                required_capabilities=["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                execution_sequence=["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                dependencies={
                    "customer_intelligence": [],
                    "market_intelligence": [],
                    "recommendation_intelligence": ["customer_intelligence", "market_intelligence"],
                },
                success_criteria=SuccessCriteria(required_outputs=["recommendation"], minimum_steps=3),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Recommendation requires prerequisite insights."),
            ),
            ProcessDefinition(
                process_id="recommendation_services_process",
                name="Recommendation Services Process",
                description="Runs prerequisite insights then service recommendation capability.",
                required_capabilities=["customer_intelligence", "market_intelligence", "recommendation_services_intelligence"],
                execution_sequence=["customer_intelligence", "market_intelligence", "recommendation_services_intelligence"],
                dependencies={
                    "customer_intelligence": [],
                    "market_intelligence": [],
                    "recommendation_services_intelligence": ["customer_intelligence", "market_intelligence"],
                },
                success_criteria=SuccessCriteria(required_outputs=["recommendation"], minimum_steps=3),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Service recommendation needs prerequisite signals."),
            ),
            ProcessDefinition(
                process_id="recommendation_campaign_process",
                name="Recommendation Campaign Process",
                description="Runs prerequisite insights then campaign recommendation capability.",
                required_capabilities=["customer_intelligence", "market_intelligence", "recommendation_campaign_intelligence"],
                execution_sequence=["customer_intelligence", "market_intelligence", "recommendation_campaign_intelligence"],
                dependencies={
                    "customer_intelligence": [],
                    "market_intelligence": [],
                    "recommendation_campaign_intelligence": ["customer_intelligence", "market_intelligence"],
                },
                success_criteria=SuccessCriteria(required_outputs=["recommendation"], minimum_steps=3),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Campaign recommendation needs prerequisite signals."),
            ),
            ProcessDefinition(
                process_id="recommendation_pricing_process",
                name="Recommendation Pricing Process",
                description="Runs pricing-sensitive market capability before pricing recommendation capability.",
                required_capabilities=["customer_intelligence", "market_pricing_intelligence", "recommendation_pricing_intelligence"],
                execution_sequence=["customer_intelligence", "market_pricing_intelligence", "recommendation_pricing_intelligence"],
                dependencies={
                    "customer_intelligence": [],
                    "market_pricing_intelligence": [],
                    "recommendation_pricing_intelligence": ["customer_intelligence", "market_pricing_intelligence"],
                },
                success_criteria=SuccessCriteria(required_outputs=["recommendation"], minimum_steps=3),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Pricing recommendation needs prerequisite signals."),
            ),
            ProcessDefinition(
                process_id="recommendation_next_actions_process",
                name="Recommendation Next Actions Process",
                description="Runs prerequisite insights then next-actions recommendation capability.",
                required_capabilities=["customer_intelligence", "market_intelligence", "recommendation_next_actions_intelligence"],
                execution_sequence=["customer_intelligence", "market_intelligence", "recommendation_next_actions_intelligence"],
                dependencies={
                    "customer_intelligence": [],
                    "market_intelligence": [],
                    "recommendation_next_actions_intelligence": ["customer_intelligence", "market_intelligence"],
                },
                success_criteria=SuccessCriteria(required_outputs=["recommendation"], minimum_steps=3),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Next-actions recommendation needs prerequisite signals."),
            ),
            ProcessDefinition(
                process_id="growth_workflow_process",
                name="Growth Workflow Process",
                description="Runs customer, market, recommendation, sales, campaign, and content capabilities as a single growth workflow.",
                required_capabilities=[
                    "customer_intelligence",
                    "market_intelligence",
                    "recommendation_intelligence",
                    "sales_intelligence",
                    "campaign_intelligence",
                    "content_intelligence",
                    "growth_intelligence",
                ],
                execution_sequence=[
                    "customer_intelligence",
                    "market_intelligence",
                    "recommendation_intelligence",
                    "sales_intelligence",
                    "campaign_intelligence",
                    "content_intelligence",
                    "growth_intelligence",
                ],
                dependencies={
                    "customer_intelligence": [],
                    "market_intelligence": [],
                    "recommendation_intelligence": ["customer_intelligence", "market_intelligence"],
                    "sales_intelligence": ["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                    "campaign_intelligence": ["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                    "content_intelligence": ["customer_intelligence", "market_intelligence", "recommendation_intelligence"],
                    "growth_intelligence": [
                        "customer_intelligence",
                        "market_intelligence",
                        "recommendation_intelligence",
                        "sales_intelligence",
                        "campaign_intelligence",
                        "content_intelligence",
                    ],
                },
                success_criteria=SuccessCriteria(required_outputs=["growth"], minimum_steps=7),
                failure_strategy=FailureStrategy(strategy_type="stop", continue_on_failure=False, notes="Growth workflow requires all prerequisite growth capabilities."),
            ),
        ]
        return {definition.process_id: definition for definition in definitions}

    def list_processes(self) -> List[ProcessDefinition]:
        return list(self._processes.values())

    def get(self, process_id: str) -> Optional[ProcessDefinition]:
        return self._processes.get(process_id)

    def register(self, process: ProcessDefinition) -> None:
        self._processes[process.process_id] = process
