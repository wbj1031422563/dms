"""引导配置与播放记录的边界；不在服务端假装验证目标页面 DOM。"""
import hashlib
import json
import re

from rest_framework import serializers

MAX_STEPS = 40


def validate_route(value, *, inherit=False, wildcard=False):
    value = value.strip()
    if (inherit and not value) or (wildcard and value == "*"):
        return value
    if not value.startswith("/") or value.startswith("//") or re.search(r"[?#\\\s\x00-\x1f]", value):
        raise serializers.ValidationError("请填写站内路由 path，不含域名、查询参数或锚点")
    if any(part in (".", "..") for part in value.split("/")) or "%" in value:
        raise serializers.ValidationError("请填写未编码的规范站内路径")
    return value.rstrip("/") or "/"


class GuideStepInput(serializers.Serializer):
    target = serializers.CharField(max_length=256)
    route = serializers.CharField(max_length=256, allow_blank=True, default="")
    title = serializers.CharField(max_length=64, allow_blank=True, default="")
    description = serializers.CharField(max_length=2000, allow_blank=True, default="")
    anchor_text = serializers.CharField(max_length=128, allow_blank=True, default="")
    anchor_src = serializers.CharField(max_length=512, allow_blank=True, default="")
    follow_target = serializers.BooleanField(default=False)

    def validate_target(self, value):
        if value.lower() in ("body", "html", "*") or re.search(r"[\x00-\x1f]", value):
            raise serializers.ValidationError("请选择具体页面区域，不能使用整页目标")
        return value

    def validate_route(self, value):
        return validate_route(value, inherit=True)


class GuideStepsInput(serializers.Serializer):
    steps = GuideStepInput(many=True, allow_empty=True, max_length=MAX_STEPS)
    base_revision = serializers.RegexField(r"^[a-f0-9]{64}$", required=False)

    def validate_steps(self, steps):
        current_route = ""
        for index, step in enumerate(steps):
            current_route = step["route"] or current_route
            if not step["follow_target"]:
                continue
            next_route = steps[index + 1]["route"] if index + 1 < len(steps) else ""
            if not current_route or not next_route or current_route == next_route:
                raise serializers.ValidationError(
                    f"第 {index + 1} 步：跟随目标跳转需要明确当前页面，且紧接的下一步须填写不同的站内路由"
                )
        return steps


class GuideCompleteInput(serializers.Serializer):
    tour_id = serializers.IntegerField(min_value=1)
    outcome = serializers.ChoiceField(choices=["completed", "dismissed", "skipped"], default="completed")
    revision = serializers.RegexField(r"^[a-f0-9]{64}$", required=False)


def guide_revision(tour):
    # 排除记录时间等无关数据，同一配置始终得到相同版本指纹。
    steps = []
    for step in tour.steps.all():
        fields = {key: getattr(step, key) for key in ("order", "route", "target", "title", "description", "anchor_text", "anchor_src")}
        # 默认模式沿用原版本指纹，避免升级后重复推送存量引导。
        if step.follow_target:
            fields["follow_target"] = True
        steps.append(fields)
    data = {"name": tour.name, "code": tour.code, "route": tour.route, "sort": tour.sort, "steps": steps}
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def configuration_errors(tour):
    errors = []
    try:
        validate_route(tour.route, wildcard=True)
        steps = [{key: getattr(step, key) for key in ("route", "target", "title", "description", "anchor_text", "anchor_src", "follow_target")} for step in tour.steps.all()]
        validator = GuideStepsInput(data={"steps": steps})
        if not validator.is_valid():
            errors.append("步骤配置不符合契约，请编辑修正")
        if not steps:
            errors.append("请先添加引导步骤")
    except serializers.ValidationError:
        errors.append("生效路由不合法")
    return errors
