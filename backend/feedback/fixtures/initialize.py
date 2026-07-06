# -*- coding: utf-8 -*-
import os
import sys

# 直接运行本脚本时，将 backend 根目录加入 sys.path（否则找不到 application 包）
_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "application.settings")
django.setup()
from dvadmin.system.fixtures.initSerializer import MenuInitSerializer
from dvadmin.utils.core_initialize import CoreInitialize


class Initialize(CoreInitialize):
    def init_menu(self):
        self.init_base(
            MenuInitSerializer,
            unique_fields=["name", "web_path", "component", "component_name"],
        )

    def run(self):
        self.init_menu()


if __name__ == "__main__":
    Initialize(app="feedback").run()
