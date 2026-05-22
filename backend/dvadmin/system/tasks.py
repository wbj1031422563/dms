import logging
import os
from datetime import datetime, timedelta
from hashlib import md5
from io import BytesIO
from time import sleep

from openpyxl import Workbook
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter
from django.core.files.base import ContentFile
from django.utils import timezone
from django.conf import settings

from application.celery import app
from application import dispatch
from dvadmin.system.models import DownloadCenter

logger = logging.getLogger(__name__)


def _is_minio_object_key(file_url: str) -> bool:
    if not file_url:
        return False
    if file_url.startswith(("http://", "https://")):
        minio_url = getattr(settings, "MINIO_URL", None)
        return bool(minio_url and file_url.startswith(minio_url))
    return not file_url.startswith(("media/", "/media/"))


def _delete_download_file(instance: DownloadCenter):
    """删除下载中心的实际文件（本地 MEDIA 或 MinIO），与 DownloadCenterViewSet.destroy 保持一致。"""
    try:
        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if instance.file_url:
            if file_engine == "minio" or _is_minio_object_key(instance.file_url):
                from dvadmin.utils.minio_storage import minio_delete

                minio_delete(instance.file_url)

        # url 为本地 FileField 路径时才尝试删除 MEDIA 文件
        if instance.url:
            file_path = os.path.join(settings.MEDIA_ROOT, str(instance.url))
            if os.path.isfile(file_path):
                os.remove(file_path)
    except Exception as e:
        # 周期任务允许部分失败：记录日志，继续清理数据库
        logger.warning("删除下载中心文件失败(dcid=%s): %s", instance.id, e)


@app.task
def cleanup_download_center_data(
    retention_days: int = 7,
    task_statuses: list = None,
    batch_size: int = 200,
    **kwargs,
):
    """
    定时清理下载中心数据（只清理完成/失败默认状态），并删除对应的存储文件。

    kwargs:
      - retention_days: 保留天数，超过该天数的数据会被清理
      - task_statuses: 需要清理的 task_status 列表；默认 [2, 3]（完成/失败）
      - batch_size: 每批处理条数，避免一次性加载过多数据
    """
    if task_statuses is None:
        task_statuses = [2, 3]  # 2=任务完成, 3=任务失败

    # 使用 create_datetime 做过期判断，避免读取 update_datetime 影响导出中的数据
    cutoff = timezone.now() - timedelta(days=int(retention_days))

    base_qs = DownloadCenter.objects.filter(
        create_datetime__lt=cutoff,
        task_status__in=task_statuses,
    ).order_by("id")

    total_deleted = 0
    while True:
        # values_list + in 批处理：减少内存占用
        ids = list(base_qs.values_list("id", flat=True)[: int(batch_size)])
        if not ids:
            break

        instances = DownloadCenter.objects.filter(id__in=ids)
        for instance in instances:
            _delete_download_file(instance)

        # 先删除文件，再删除数据库记录
        deleted_count, _ = instances.delete()
        # Django delete() 返回 (num_deleted, dict_by_model)；这里兼容返回形态
        total_deleted += int(deleted_count) if deleted_count is not None else len(instances)

    logger.info(
        "cleanup_download_center_data 完成: retention_days=%s task_statuses=%s total_deleted=%s",
        retention_days,
        task_statuses,
        total_deleted,
    )
    return {"retention_days": retention_days, "task_statuses": task_statuses, "deleted": total_deleted}

def is_number(num):
    try:
        float(num)
        return True
    except ValueError:
        pass

    try:
        import unicodedata
        unicodedata.numeric(num)
        return True
    except (TypeError, ValueError):
        pass
    return False

def get_string_len(string):
    """
    获取字符串最大长度
    :param string:
    :return:
    """
    length = 4
    if string is None:
        return length
    if is_number(string):
        return length
    for char in string:
        length += 2.1 if ord(char) > 256 else 1
    return round(length, 1) if length <= 50 else 50

@app.task
def async_export_data(data: list, filename: str, dcid: int, export_field_label: dict):
    instance = DownloadCenter.objects.get(pk=dcid)
    instance.task_status = 1
    instance.save()
    sleep(2)
    try:
        wb = Workbook()
        ws = wb.active
        header_data = ["序号", *export_field_label.values()]
        hidden_header = ["#", *export_field_label.keys()]
        df_len_max = [get_string_len(ele) for ele in header_data]
        row = get_column_letter(len(export_field_label) + 1)
        column = 1
        ws.append(header_data)
        for index, results in enumerate(data):
            results_list = []
            for h_index, h_item in enumerate(hidden_header):
                for key, val in results.items():
                    if key == h_item:
                        if val is None or val == "":
                            results_list.append("")
                        elif isinstance(val, datetime):
                            val = val.strftime("%Y-%m-%d %H:%M:%S")
                            results_list.append(val)
                        else:
                            results_list.append(val)
                        # 计算最大列宽度
                        result_column_width = get_string_len(val)
                        if h_index != 0 and result_column_width > df_len_max[h_index]:
                            df_len_max[h_index] = result_column_width
            ws.append([index + 1, *results_list])
            column += 1
        # 　更新列宽
        for index, width in enumerate(df_len_max):
            ws.column_dimensions[get_column_letter(index + 1)].width = width
        tab = Table(displayName="Table", ref=f"A1:{row}{column}")  # 名称管理器
        style = TableStyleInfo(
            name="TableStyleLight11",
            showFirstColumn=True,
            showLastColumn=True,
            showRowStripes=True,
            showColumnStripes=True,
        )
        tab.tableStyleInfo = style
        ws.add_table(tab)
        stream = BytesIO()
        wb.save(stream)
        stream.seek(0)
        s = md5()
        while True:
            chunk = stream.read(1024)
            if not chunk:
                break
            s.update(chunk)
        stream.seek(0)
        file_bytes = stream.read()
        instance.md5sum = s.hexdigest()
        instance.file_name = filename

        instance.size = len(file_bytes)

        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if file_engine == "minio":
            from django.conf import settings
            from dvadmin.utils.minio_storage import minio_upload_bytes, _normalize_path_prefix

            path_prefix = _normalize_path_prefix()
            object_name = f"{path_prefix}files/dlct/{instance.md5sum[:1]}/{instance.md5sum[1:2]}/{filename}"
            file_url = minio_upload_bytes(
                file_bytes,
                object_name,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            instance.file_url = file_url
        else:
            instance.url.save(filename, ContentFile(file_bytes))
        instance.task_status = 2
    except Exception as e:
        instance.task_status = 3
        instance.description = str(e)[:250]
    instance.save()
