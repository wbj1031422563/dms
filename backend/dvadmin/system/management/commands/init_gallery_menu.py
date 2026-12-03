# -*- coding: utf-8 -*-
"""
创建或更新「图库」菜单与「画廊管理」按钮权限，并为 admin 角色授权。

用法：
  python manage.py init_gallery_menu
"""
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "初始化图库菜单与画廊管理按钮权限，并授权 admin"

    def handle(self, *args, **options):
        from dvadmin.system.models import Menu, MenuButton, Role, RoleMenuButtonPermission, RoleMenuPermission

        menu_items = [
            {
                "name": "图片图库",
                "web_path": "/gallery",
                "component": "gallery/index",
                "component_name": "gallery",
                "sort": 1,
                "icon": "iconfont icon-tupian",
                "cache": True,
            },
            {
                "name": "图库管理",
                "web_path": "/gallery/manage",
                "component": "gallery/manage/index",
                "component_name": "galleryManage",
                "sort": 2,
                "icon": "iconfont icon-tupian",
                "cache": True,
            },
        ]

        menu_buttons = [
            {"name": "相册查询", "value": "galleryManage:AlbumSearch", "api": "/api/gallery/albums/", "method": 0},
            {"name": "相册详情", "value": "galleryManage:AlbumRetrieve", "api": "/api/gallery/albums/{id}/", "method": 0},
            {"name": "相册图片", "value": "galleryManage:AlbumImages", "api": "/api/gallery/albums/{id}/images/", "method": 0},
            {"name": "相册新增", "value": "galleryManage:AlbumCreate", "api": "/api/gallery/albums/", "method": 1},
            {"name": "相册编辑", "value": "galleryManage:AlbumUpdate", "api": "/api/gallery/albums/{id}/", "method": 2},
            {"name": "相册删除", "value": "galleryManage:AlbumDelete", "api": "/api/gallery/albums/{id}/", "method": 3},
            {"name": "图片查询", "value": "galleryManage:ImageSearch", "api": "/api/gallery/images/", "method": 0},
            {"name": "图片详情", "value": "galleryManage:ImageRetrieve", "api": "/api/gallery/images/{id}/", "method": 0},
            {"name": "图片编辑", "value": "galleryManage:ImageUpdate", "api": "/api/gallery/images/{id}/", "method": 2},
            {"name": "图片删除", "value": "galleryManage:ImageDelete", "api": "/api/gallery/images/{id}/", "method": 3},
            {"name": "图片上传", "value": "galleryManage:ImageUpload", "api": "/api/gallery/images/bulk-upload/", "method": 1},
            {"name": "设为封面", "value": "galleryManage:ImageSetCover", "api": "/api/gallery/images/{id}/set_cover/", "method": 1},
            {"name": "批量编辑", "value": "galleryManage:ImageBulkUpdate", "api": "/api/gallery/images/bulk-update/", "method": 1},
            {"name": "批量移动", "value": "galleryManage:ImageBulkMove", "api": "/api/gallery/images/bulk-move/", "method": 1},
            {"name": "批量删除", "value": "galleryManage:ImageBulkDelete", "api": "/api/gallery/images/bulk-delete/", "method": 1},
            {"name": "企业查询", "value": "galleryManage:EnterpriseSearch", "api": "/api/gallery/enterprises/", "method": 0},
            {"name": "企业新增", "value": "galleryManage:EnterpriseCreate", "api": "/api/gallery/enterprises/", "method": 1},
            {"name": "企业编辑", "value": "galleryManage:EnterpriseUpdate", "api": "/api/gallery/enterprises/{id}/", "method": 2},
            {"name": "企业删除", "value": "galleryManage:EnterpriseDelete", "api": "/api/gallery/enterprises/{id}/", "method": 3},
            {"name": "业务查询", "value": "galleryManage:MachineTypeSearch", "api": "/api/gallery/machine-types/", "method": 0},
            {"name": "业务新增", "value": "galleryManage:MachineTypeCreate", "api": "/api/gallery/machine-types/", "method": 1},
            {"name": "业务编辑", "value": "galleryManage:MachineTypeUpdate", "api": "/api/gallery/machine-types/{id}/", "method": 2},
            {"name": "业务删除", "value": "galleryManage:MachineTypeDelete", "api": "/api/gallery/machine-types/{id}/", "method": 3},
            {"name": "平台查询", "value": "galleryManage:PlatformSearch", "api": "/api/gallery/platforms/", "method": 0},
            {"name": "平台新增", "value": "galleryManage:PlatformCreate", "api": "/api/gallery/platforms/", "method": 1},
            {"name": "平台编辑", "value": "galleryManage:PlatformUpdate", "api": "/api/gallery/platforms/{id}/", "method": 2},
            {"name": "平台删除", "value": "galleryManage:PlatformDelete", "api": "/api/gallery/platforms/{id}/", "method": 3},
            {"name": "机型查询", "value": "galleryManage:ThemeSearch", "api": "/api/gallery/themes/", "method": 0},
            {"name": "机型新增", "value": "galleryManage:ThemeCreate", "api": "/api/gallery/themes/", "method": 1},
            {"name": "机型编辑", "value": "galleryManage:ThemeUpdate", "api": "/api/gallery/themes/{id}/", "method": 2},
            {"name": "机型删除", "value": "galleryManage:ThemeDelete", "api": "/api/gallery/themes/{id}/", "method": 3},
            {"name": "产品查询", "value": "galleryManage:ProductSearch", "api": "/api/product/products/", "method": 0},
            {"name": "产品新增", "value": "galleryManage:ProductCreate", "api": "/api/product/products/", "method": 1},
            {"name": "产品编辑", "value": "galleryManage:ProductUpdate", "api": "/api/product/products/{id}/", "method": 2},
            {"name": "产品删除", "value": "galleryManage:ProductDelete", "api": "/api/product/products/{id}/", "method": 3},
            {"name": "版本查询", "value": "galleryManage:VersionSearch", "api": "/api/product/versions/", "method": 0},
            {"name": "版本新增", "value": "galleryManage:VersionCreate", "api": "/api/product/versions/", "method": 1},
            {"name": "版本编辑", "value": "galleryManage:VersionUpdate", "api": "/api/product/versions/{id}/", "method": 2},
            {"name": "版本删除", "value": "galleryManage:VersionDelete", "api": "/api/product/versions/{id}/", "method": 3},
            {"name": "视图类型查询", "value": "galleryManage:ViewTypeSearch", "api": "/api/product/view-types/", "method": 0},
            {"name": "视图类型新增", "value": "galleryManage:ViewTypeCreate", "api": "/api/product/view-types/", "method": 1},
            {"name": "视图类型编辑", "value": "galleryManage:ViewTypeUpdate", "api": "/api/product/view-types/{id}/", "method": 2},
            {"name": "视图类型删除", "value": "galleryManage:ViewTypeDelete", "api": "/api/product/view-types/{id}/", "method": 3},
            {"name": "绑定记录查询", "value": "galleryManage:AssetSearch", "api": "/api/product/assets/", "method": 0},
            {"name": "绑定记录新增", "value": "galleryManage:AssetCreate", "api": "/api/product/assets/", "method": 1},
            {"name": "绑定记录编辑", "value": "galleryManage:AssetUpdate", "api": "/api/product/assets/{id}/", "method": 2},
            {"name": "绑定记录删除", "value": "galleryManage:AssetDelete", "api": "/api/product/assets/{id}/", "method": 3},
            {"name": "数据质量查询", "value": "galleryManage:DataQualitySearch", "api": "/api/gallery/data-quality/", "method": 0},
            {"name": "封面关系修复", "value": "galleryManage:DataQualityRepair", "api": "/api/gallery/data-quality/repair/", "method": 1},
            {"name": "存储配置查询", "value": "galleryManage:StorageConfigGet", "api": "/api/gallery/storage-config/", "method": 0},
            {"name": "存储配置修改", "value": "galleryManage:StorageConfigUpdate", "api": "/api/gallery/storage-config/", "method": 2},
            {"name": "视频元信息", "value": "galleryManage:VideoMeta", "api": "/api/gallery/images/{id}/video-meta/", "method": 0},
            {"name": "抽帧预览", "value": "galleryManage:ExtractFramesPreview", "api": "/api/gallery/images/{id}/extract-frames/preview/", "method": 1},
            {"name": "抽帧保存", "value": "galleryManage:ExtractFramesSave", "api": "/api/gallery/images/{id}/extract-frames/save/", "method": 1},
        ]

        with transaction.atomic():
            catalog, created_catalog = Menu.objects.update_or_create(
                web_path="/gallery-root",
                defaults={
                    "parent": None,
                    "name": "图库中心",
                    "icon": "iconfont icon-tupian",
                    "sort": 58,
                    "is_link": False,
                    "is_catalog": True,
                    "component": "",
                    "component_name": "",
                    "status": True,
                    "visible": True,
                    "cache": False,
                },
            )
            self.stdout.write(
                self.style.SUCCESS("图库中心目录: %s (id=%s)" % ("新建" if created_catalog else "已更新", catalog.id))
            )

            menus = {}
            for item in menu_items:
                menu, created = Menu.objects.update_or_create(
                    web_path=item["web_path"],
                    defaults={
                        "parent": catalog,
                        "name": item["name"],
                        "icon": item["icon"],
                        "sort": item["sort"],
                        "is_link": False,
                        "is_catalog": False,
                        "component": item["component"],
                        "component_name": item["component_name"],
                        "status": True,
                        "visible": True,
                        "cache": item["cache"],
                    },
                )
                menus[item["component_name"]] = menu
                self.stdout.write("  - %s %s web_path=%s" % (item["name"], "[created]" if created else "[updated]", item["web_path"]))

            manage_menu = menus["galleryManage"]
            button_objects = []
            for item in menu_buttons:
                button, created = MenuButton.objects.update_or_create(
                    value=item["value"],
                    defaults={
                        "menu": manage_menu,
                        "name": item["name"],
                        "api": item["api"],
                        "method": item["method"],
                    },
                )
                button_objects.append(button)
                self.stdout.write("  - button %s %s" % (item["value"], "[created]" if created else "[updated]"))

            role = Role.objects.filter(key="admin").first()
            if role:
                for menu in [catalog, *menus.values()]:
                    # 历史数据库可能已经存在重复授权；初始化只需要保证至少有一条，
                    # 不在这里删除重复数据，避免影响其他角色或审计记录。
                    if not RoleMenuPermission.objects.filter(role=role, menu=menu).exists():
                        RoleMenuPermission.objects.create(role=role, menu=menu)
                for button in button_objects:
                    if not RoleMenuButtonPermission.objects.filter(role=role, menu_button=button).exists():
                        RoleMenuButtonPermission.objects.create(role=role, menu_button=button)
                self.stdout.write(self.style.SUCCESS("已为 admin 角色授权图库菜单与按钮"))
            else:
                self.stdout.write(self.style.WARNING("未找到 key=admin 的角色，已跳过角色授权"))

        self.stdout.write(self.style.SUCCESS("完成。请重新登录或刷新菜单缓存。"))
