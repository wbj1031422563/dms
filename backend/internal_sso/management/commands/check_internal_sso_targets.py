"""检查内部 SSO 目标系统登记与生产发布前置条件。"""

import re
from urllib.parse import urlparse

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


TARGET_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")


def _is_http_url(value):
    parsed = urlparse(str(value or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _target_secret(entry):
    if isinstance(entry, dict):
        return str(entry.get("secret") or entry.get("shared_secret") or "").strip()
    return ""


class Command(BaseCommand):
    help = "检查 INTERNAL_SSO_TARGETS 的地址、密钥和目标标识配置"

    def add_arguments(self, parser):
        parser.add_argument(
            "--target",
            default="",
            help="只检查指定目标系统；不传则检查全部目标",
        )
        parser.add_argument(
            "--strict",
            action="store_true",
            help="将缺少 introspect 或目标独立密钥视为错误，适合发布前/CI 检查",
        )

    def handle(self, *args, **options):
        targets = getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {}
        selected = str(options.get("target") or "").strip()
        strict = bool(options.get("strict"))

        if not isinstance(targets, dict):
            raise CommandError("INTERNAL_SSO_TARGETS 必须是字典")
        if selected:
            if selected not in targets:
                raise CommandError(f"未登记目标系统: {selected}")
            targets = {selected: targets[selected]}
        if not targets:
            message = "未配置 INTERNAL_SSO_TARGETS"
            if strict:
                raise CommandError(message)
            self.stdout.write(self.style.WARNING(message + "；当前没有可联调的内部 SSO 目标"))
            return

        errors = []
        warnings = []
        landing_urls = {}
        introspect_urls = {}
        require_target_secret = bool(
            getattr(settings, "INTERNAL_SSO_REQUIRE_TARGET_SECRET", False)
        )
        self.stdout.write(
            f"内部 SSO 目标检查：{len(targets)} 个，"
            f"目标独立密钥={'必需' if require_target_secret or strict else '兼容模式'}"
        )

        for target, raw_entry in targets.items():
            target = str(target or "").strip()
            if isinstance(raw_entry, str):
                entry = {"landing": raw_entry}
            elif isinstance(raw_entry, dict):
                entry = dict(raw_entry)
            else:
                entry = {}
            landing = str(entry.get("landing") or "").strip()
            introspect = str(entry.get("introspect") or "").strip()
            has_secret = bool(_target_secret(entry))
            row_errors = []
            row_warnings = []

            if not isinstance(raw_entry, (str, dict)):
                row_errors.append("目标配置必须是 URL 字符串或配置字典")

            if not TARGET_PATTERN.fullmatch(target):
                row_errors.append("target 只能包含字母、数字、_、.、:、-，且不超过 64 位")
            if not _is_http_url(landing):
                row_errors.append("landing 必须是 http/https URL")
            elif landing in landing_urls:
                row_errors.append(f"landing 与 {landing_urls[landing]} 重复")
            else:
                landing_urls[landing] = target

            if not introspect:
                message = "未配置 introspect（仅能出站，无法支持目标系统入站）"
                (row_errors if strict else row_warnings).append(message)
            elif not _is_http_url(introspect):
                row_errors.append("introspect 必须是 http/https URL")
            elif introspect in introspect_urls:
                row_errors.append(f"introspect 与 {introspect_urls[introspect]} 重复")
            else:
                introspect_urls[introspect] = target

            if not has_secret:
                message = "未配置目标独立 secret"
                (row_errors if strict or require_target_secret else row_warnings).append(message)

            status = "ERROR" if row_errors else ("WARN" if row_warnings else "OK")
            self.stdout.write(f"  [{status}] {target or '<empty>'}")
            self.stdout.write(f"      landing: {landing or '<missing>'}")
            self.stdout.write(f"      introspect: {introspect or '<missing>'}")
            self.stdout.write(f"      target secret: {'configured' if has_secret else 'missing'}")
            for message in row_errors:
                errors.append(f"{target or '<empty>'}: {message}")
            for message in row_warnings:
                warnings.append(f"{target or '<empty>'}: {message}")

        if warnings:
            self.stdout.write(self.style.WARNING(f"警告 {len(warnings)} 项："))
            for message in warnings:
                self.stdout.write(f"  - {message}")
        if errors:
            self.stdout.write(self.style.ERROR(f"错误 {len(errors)} 项："))
            for message in errors:
                self.stdout.write(f"  - {message}")
            raise CommandError("内部 SSO 目标检查失败，请修复配置后再发布")

        self.stdout.write(self.style.SUCCESS("内部 SSO 目标检查通过"))
