"""图库相册与封面关系的一致性维护工具。

相册和图片之间存在两个方向的引用：图片属于相册，同时相册保存一张封面图片。
这里集中处理封面切换、移动、删除等场景，避免不同入口各自维护出不同结果。
"""

from django.db import transaction

from dvadmin.gallery.models import GalleryAlbum, GalleryImage


def sync_album_cover(album_id, preferred_image_id=None):
    """修复一个相册的封面关系，并保证最多只有一张封面。

    ``preferred_image_id`` 有值时优先使用该图片；没有值时优先保留相册当前
    的有效封面，其次选择图片上的 ``is_cover`` 标记，最后允许相册无封面。
    调用方可以在外层事务中重复调用，本函数本身也会保证原子性。
    """

    if not album_id:
        return None

    with transaction.atomic():
        album = GalleryAlbum.objects.select_for_update().get(pk=album_id)
        images = GalleryImage.objects.filter(album_id=album_id)

        selected = None
        if preferred_image_id is not None:
            selected = images.filter(pk=preferred_image_id).first()
            if selected is None:
                raise ValueError("封面图片不属于目标相册。")
        else:
            # 优先保留相册指针；历史数据可能只有 is_cover 标记，因此再降级选择。
            if album.cover_image_id:
                selected = images.filter(pk=album.cover_image_id).first()
            if selected is None:
                selected = images.filter(is_cover=True).order_by("id").first()
            if selected is None:
                # 原封面被移动/删除后，保留相册有内容时的可用封面。
                selected = images.order_by("id").first()

        if selected is None:
            images.filter(is_cover=True).update(is_cover=False)
            if album.cover_image_id is not None:
                album.cover_image_id = None
                album.save(update_fields=["cover_image"])
            return None

        images.exclude(pk=selected.pk).filter(is_cover=True).update(is_cover=False)
        if not selected.is_cover:
            images.filter(pk=selected.pk).update(is_cover=True)
        if album.cover_image_id != selected.pk:
            album.cover_image_id = selected.pk
            album.save(update_fields=["cover_image"])
        return selected.pk
