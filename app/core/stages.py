from dataclasses import dataclass, replace
from typing import Callable

from app.core.models import ProductRecord


@dataclass(frozen=True)
class Stage:
    name: str
    action: Callable[[ProductRecord, dict], None]
    requires: tuple[str, ...] = ()
    enabled: bool = True
    label: str = ""


class StageGraph:
    """确定性拓扑排序；插件可插入、替换或停用，不依赖 GUI。"""
    def __init__(self, stages):
        self.stages = list(stages)
        self.by_name = {stage.name: stage for stage in self.stages}
        if len(self.by_name) != len(self.stages): raise ValueError("流水线阶段名称重复")
        self.ordered = []
        active, completed = set(), set()
        def visit(name):
            if name in completed: return
            if name in active: raise ValueError("流水线依赖存在环：" + name)
            if name not in self.by_name: raise ValueError("流水线依赖不存在：" + name)
            active.add(name)
            for dependency in self.by_name[name].requires: visit(dependency)
            active.remove(name); completed.add(name)
            self.ordered.append(self.by_name[name])
        for stage in self.stages: visit(stage.name)

    def insert(self, stage, before):
        if before not in self.by_name: raise ValueError("目标阶段不存在：" + before)
        stages = [replace(item, requires=item.requires + (stage.name,)) if item.name == before else item for item in self.stages]
        stages.append(stage)
        return StageGraph(stages)

    def run(self, product, context, check_cancel, on_stage):
        for stage in self.ordered:
            check_cancel()
            if product.status in ("error", "rejected", "pricing_fail", "cancelled"): break
            if stage.enabled: stage.action(product, context)
            else: product.warn("stage_disabled：" + stage.name)
            on_stage(stage, product)
