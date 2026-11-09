"""导出内部 SSO v1 的跨语言契约与固定自测向量。"""

import json

from django.core.management.base import BaseCommand

from internal_sso.contract import build_contract_document


class Command(BaseCommand):
    help = "导出内部 SSO v1 契约；只输出测试向量，不读取生产密钥"

    def add_arguments(self, parser):
        parser.add_argument(
            "--pretty",
            action="store_true",
            help="以缩进 JSON 输出，便于保存为契约文件",
        )

    def handle(self, *args, **options):
        indent = 2 if options.get("pretty") else None
        self.stdout.write(
            json.dumps(
                build_contract_document(),
                ensure_ascii=False,
                indent=indent,
                sort_keys=bool(indent),
            )
        )
