# -*- coding: utf-8 -*-
'''生成 新版智能门户上线试运行的通知 三版 docx 文件'''

import os
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs')

FONT_TITLE = '方正小标宋简体'   # 方正小标宋简体
FONT_BODY  = '仿宋'                                    # 仿宋
FONT_HEAD  = '黑体'                                    # 黑体
FONT_SUB   = '楷体'                                    # 楷体

SZ2 = Pt(22)   # 二号
SZ3 = Pt(16)   # 三号
SZ4 = Pt(14)   # 四号

DEPT  = '收获机械研究院'          # 收获机械研究院
PDATE = '（发布日期待定）'    # （发布日期待定）

# ─── helpers ───────────────────────────────────────────────

def _run(p, text, font, size, bold=False, align=None):
    if align:
        p.alignment = align
    run = p.add_run(text)
    run.font.size = size
    run.font.name = font
    run.bold = bold
    run._element.rPr.rFonts.set(qn('w:eastAsia'), font)
    return run


def _title(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(12)
    _run(p, text, FONT_TITLE, SZ2, align=WD_ALIGN_PARAGRAPH.CENTER)


def _body(doc, text, indent=True):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    if indent:
        p.paragraph_format.first_line_indent = SZ3 * 2
    _run(p, text, FONT_BODY, SZ3)


def _h(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.first_line_indent = SZ3 * 2
    _run(p, text, FONT_HEAD, SZ3, bold=True)


def _sub(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.first_line_indent = SZ3 * 2
    _run(p, text, FONT_SUB, SZ3)


def _table(doc, headers, rows):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers), style='Table Grid')
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        p = t.rows[0].cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(p, h, FONT_HEAD, SZ4, bold=True)
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            p = t.rows[ri + 1].cells[ci].paragraphs[0]
            _run(p, val, FONT_BODY, SZ4)
    doc.add_paragraph()


def _footer(doc):
    doc.add_paragraph()
    for text in [DEPT, PDATE]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _run(p, text, FONT_BODY, SZ3)


def _margins(doc):
    for s in doc.sections:
        s.top_margin = Cm(3.7)
        s.bottom_margin = Cm(3.5)
        s.left_margin = Cm(2.8)
        s.right_margin = Cm(2.6)


# ═══════════════════════════════════════════════════════════
# V1 标准版 (7节, 与MD一致)
# ═══════════════════════════════════════════════════════════

def v1(path):
    doc = Document()
    _margins(doc)
    _title(doc, '关于新版智能门户上线试运行的通知')
    _body(doc, '')
    _body(doc, '各相关单位：')
    _body(doc,
        '新版智能门户系统建设项目于2026年X月启动实施，截至目前已完成需求调研、'
        '详细设计、系统实现、功能测试、期初数据处理等工作，并已接入集团统一身份'
        '认证系统，当前处于上线准备阶段。经过从多维度对系统上线准备情况进行评估，'
        '已具备上线试运行条件。现将有关事宜通知如下：')

    _h(doc, '一、系统上线时间')
    _body(doc, '待定。')

    _h(doc, '二、系统使用范围')
    _body(doc, '本次上线范围：研究总院。')

    _h(doc, '三、系统访问方式')
    _body(doc,
        '登录方式一（推荐）：在浏览器中访问门户地址，选择“统一身份认证”标签，'
        '输入集团统一账号及密码登录。首次登录系统将自动同步账号信息并分配默认权限。'
        '已登录统一身份认证的用户，打开门户时将自动识别身份，无需重复输入账号密码。')
    _body(doc,
        '登录方式二：在登录页选择“账号密码登录”标签，使用管理员分配的本地账号登录。')
    _table(doc, ['项目', '内容'], [
        ['访问地址', 'http://[服务器IP]/'],
        ['推荐浏览器', 'Chrome、Edge 最新版本'],
        ['网络要求', '公司内网']])

    _h(doc, '四、核心功能模块')
    _body(doc, '本期上线涵盖以下功能模块：')
    _table(doc, ['模块', '功能概述', '备注'], [
        ['智能门户首页', '个性化工作台，集中展示待办事项与常用入口，首页实时推送日常贴士及通知公告', ''],
        ['日常贴士', '贴士分类浏览、关键词搜索、重要程度及时间范围筛选；后台支持贴士创建、编辑、发布及下架管理', '后台仅管理员可用'],
        ['图库管理', '图片及视频资源统一管理，支持企业→业务→平台→机型四级分类；上传、批量编辑、缩略图生成、视频抽帧、产品版本绑定', ''],
        ['产品管理', '产品信息及编码维护，版本号与发布日期管理，视图类型自定义（正面/侧面/后视/内饰等）', ''],
        ['办公用品管理', '办公用品申请提交与审批流程，支持按创建时间范围查询及导出', ''],
        ['党委信息与资讯快报', '党委信息与资讯快报的发布、浏览及检索，支持按发布时间与创建时间范围查询', '发布仅管理员可用'],
        ['统一身份认证', '对接集团统一身份认证系统，支持 SSO 单点登录、账号信息自动同步', '']])

    _h(doc, '五、注意事项')
    _sub(doc, '（一）账号权限')
    _body(doc,
        '试用期间，研究总院人员的账号已统一开通。用户可使用集团统一身份认证账号'
        '直接登录，首次登录后系统将自动分配基础权限。如需额外权限，请联系系统管理员。')
    _sub(doc, '（二）浏览器要求')
    _body(doc,
        '建议使用 Chrome 或 Edge 浏览器访问系统。当使用统一身份认证登录时，'
        '可能需要允许浏览器弹窗以完成 SSO 认证流程。')
    _sub(doc, '（三）密码安全')
    _body(doc, '请勿将账号密码告知他人，统一身份认证用户请妥善保管集团统一账号。')

    _h(doc, '六、问题的咨询与反馈')
    _body(doc,
        '系统上线后，用户在系统使用过程中，如遇到系统操作、功能、需求等问题，'
        '可联系项目组成员进行反馈。')
    _body(doc, '联系人：王柏景　[电话]　[邮箱]')

    _h(doc, '七、后续计划')
    _body(doc,
        '试运行期间将根据研究总院的反馈意见持续优化系统功能。试运行结束后，'
        '面向全公司开放并组织集中操作培训。')
    _body(doc, '特此通知。')

    _footer(doc)
    doc.save(path)
    print('OK: ' + path)


# ═══════════════════════════════════════════════════════════
# V2 精简版 (7节, 篇幅压缩约40%)
# ═══════════════════════════════════════════════════════════

def v2(path):
    doc = Document()
    _margins(doc)
    _title(doc, '关于新版智能门户上线试运行的通知')
    _body(doc, '')
    _body(doc, '各相关单位：')
    _body(doc,
        '新版智能门户系统已完成需求调研、功能开发及系统测试，并接入集团统一身份'
        '认证系统，具备上线试运行条件。现将有关事宜通知如下：')

    _h(doc, '一、系统上线时间')
    _body(doc, '待定。')

    _h(doc, '二、系统使用范围')
    _body(doc, '本次上线范围：研究总院。')

    _h(doc, '三、系统访问方式')
    _body(doc,
        '登录方式一（推荐）：访问门户地址，选择“统一身份认证”标签，'
        '使用集团统一账号密码登录，系统将自动同步账号信息。')
    _body(doc,
        '登录方式二：选择“账号密码登录”标签，使用本地账号登录。')
    _table(doc, ['项目', '内容'], [
        ['访问地址', 'http://[服务器IP]/'],
        ['推荐浏览器', 'Chrome、Edge 最新版本'],
        ['网络要求', '公司内网']])

    _h(doc, '四、核心功能模块')
    _table(doc, ['模块', '功能概述'], [
        ['智能门户首页', '个性化工作台，待办事项、常用入口、贴士及通知公告推送'],
        ['日常贴士', '贴士分类浏览与搜索，后台可创建、编辑、发布及下架'],
        ['图库管理', '图片/视频资源管理，四级分类，上传、编辑、产品版本绑定'],
        ['产品管理', '产品信息、版本号、视图类型维护'],
        ['办公用品管理', '办公用品申请审批流程，支持查询及导出'],
        ['党委信息与资讯快报', '党委信息及资讯快报的发布、浏览及检索'],
        ['统一身份认证', '对接集团统一身份认证系统，SSO 单点登录']])

    _h(doc, '五、注意事项')
    _body(doc,
        '试用期间，研究总院人员账号已开通，可使用统一身份认证或本地账号登录。'
        '建议使用 Chrome 或 Edge 浏览器，首次使用统一身份认证时需允许弹窗。'
        '请妥善保管账号密码，勿告知他人。如需额外权限，请联系系统管理员。')

    _h(doc, '六、问题的咨询与反馈')
    _body(doc, '联系人：王柏景　[电话]　[邮箱]')

    _h(doc, '七、后续计划')
    _body(doc, '试运行期间根据反馈持续优化，试运行结束后面向全公司推广。')
    _body(doc, '特此通知。')

    _footer(doc)
    doc.save(path)
    print('OK: ' + path)


# ═══════════════════════════════════════════════════════════
# V3 详细版 (9节, 含部署安排/权限体系/培训计划)
# ═══════════════════════════════════════════════════════════

def v3(path):
    doc = Document()
    _margins(doc)
    _title(doc, '关于新版智能门户上线试运行的通知')
    _body(doc, '')
    _body(doc, '各相关单位：')
    _body(doc,
        '新版智能门户系统建设项目于2026年X月启动实施，截至目前已完成需求调研、'
        '详细设计、系统实现、功能测试、期初数据处理等工作，并已接入集团统一身份'
        '认证系统，当前处于上线准备阶段。经过从多维度对系统上线准备情况进行评估，'
        '已具备上线试运行条件。现将有关事宜通知如下：')

    _h(doc, '一、系统上线时间')
    _body(doc, '待定。')
    _body(doc,
        '上线前将进行系统最终部署及配置检查，部署期间系统暂不可用，请相关单位提前知悉。')

    _h(doc, '二、系统使用范围')
    _body(doc, '本次上线范围：研究总院。')
    _body(doc, '后续根据试运行情况，逐步向全公司各单位推广使用。')

    _h(doc, '三、系统访问方式')
    _sub(doc, '（一）统一身份认证登录（推荐）')
    _body(doc,
        '在浏览器中访问门户地址，选择“统一身份认证”标签，输入集团统一账号'
        '及密码登录。首次登录系统将自动同步账号信息（姓名、邮箱、手机号、所属部门等）'
        '并分配默认权限。已登录统一身份认证的用户，打开门户时将自动识别身份，无需重复'
        '输入账号密码。')
    _sub(doc, '（二）本地账号登录')
    _body(doc,
        '在登录页选择“账号密码登录”标签，使用管理员分配的本地账号登录。'
        '本地账号适用于尚未注册集团统一身份认证的用户。')
    _sub(doc, '（三）访问信息')
    _table(doc, ['项目', '内容'], [
        ['访问地址', 'http://[服务器IP]/'],
        ['推荐浏览器', 'Chrome、Edge 最新版本'],
        ['网络要求', '公司内网'],
        ['认证协议', '集团统一身份认证（IAM）+ 本地账号兜底'],
        ['存储方式', '本地存储 / MinIO 对象存储双模式']])

    _h(doc, '四、核心功能模块')
    _body(doc, '本期上线涵盖以下七大功能模块：')
    _table(doc, ['模块', '子功能', '说明', '备注'], [
        ['智能门户首页', '个性化工作台', '集中展示待办事项、常用功能入口', ''],
        ['', '信息推送', '首页实时推送日常贴士及通知公告', ''],
        ['日常贴士', '贴士浏览', '分类浏览、关键词搜索、重要程度及时间范围筛选', ''],
        ['', '后台管理', '贴士创建、编辑、发布、下架，富文本编辑，附件上传', '管理员'],
        ['图库管理', '资源管理', '图片及视频上传、批量编辑、删除、相册分组', ''],
        ['', '分类体系', '企业→业务→平台→机型四级分类，级联筛选', ''],
        ['', '图片处理', '缩略图自动生成、视频抽帧、封面设置、水印', ''],
        ['', '产品绑定', '图片与产品版本关联，多视图类型管理', ''],
        ['产品管理', '产品信息', '名称、编码、所属企业/机型/平台维护', ''],
        ['', '版本管理', '版本号、编码、发布日期、描述管理', ''],
        ['', '视图类型', '正面/侧面/后视/内饰等自定义', ''],
        ['办公用品管理', '申请审批', '申请提交、多级审批流程', ''],
        ['', '查询导出', '按创建时间范围查询及数据导出', ''],
        ['党委信息与资讯快报', '信息发布', '信息发布、编辑与分类管理', '管理员'],
        ['', '资讯浏览', '按发布时间、创建时间范围查询', ''],
        ['统一身份认证', 'IAM登录', '集团统一身份认证账号密码登录', ''],
        ['', 'SSO', '单点登录，跨系统免密访问', ''],
        ['', '账号同步', '首次登录自动同步用户信息及角色', '']])

    _h(doc, '五、账号与权限说明')
    _sub(doc, '（一）账号开通')
    _body(doc,
        '研究总院人员的账号已统一开通。用户可使用集团统一身份认证账号直接登录，'
        '首次登录后系统将自动分配基础权限。')
    _sub(doc, '（二）权限体系')
    _table(doc, ['角色', '适用范围', '默认权限'], [
        ['普通用户', '研究总院全体人员', '首页浏览、贴士查看、图库浏览、产品查看、办公用品申请、党委信息浏览'],
        ['管理员', '指定管理人员', '贴士管理、图库管理、产品管理、办公用品审批、党委信息发布']])
    _sub(doc, '（三）权限调整')
    _body(doc,
        '如需额外权限，请联系系统管理员。后续将根据统一身份认证系统返回的角色信息'
        '自动同步用户权限，实现权限的集中管控。')

    _h(doc, '六、部署安排')
    _sub(doc, '（一）前端资源部署')
    _body(doc,
        '系统前端静态资源通过 Nginx 进行部署，dist 目录挂载至服务器指定路径，'
        '确保静态资源的快速访问与版本管理。')
    _sub(doc, '（二）后端服务部署')
    _body(doc,
        '后端 Django 服务通过 Supervisor/Gunicorn 管理，数据库采用 MySQL。'
        '图库模块支持本地存储与 MinIO 对象存储双模式切换，当前默认使用 MinIO。')
    _sub(doc, '（三）IAM 集成部署')
    _body(doc,
        '系统已与集团统一身份认证系统完成对接，支持 Restful 认证（登录/登出/SSO）'
        '及 BIM 数据同步（账号创建/修改/删除/查询）。当前处于测试模式，上线前需切换'
        '至生产环境配置。')

    _h(doc, '七、注意事项')
    _sub(doc, '（一）浏览器要求')
    _body(doc,
        '建议使用 Chrome 或 Edge 浏览器访问系统。使用统一身份认证登录时，可能需要'
        '允许浏览器弹窗以完成 SSO 认证流程。Safari 浏览器默认阻止第三方 Cookie，'
        '可能导致 SSO 单点登录异常，建议使用 Chrome/Edge。')
    _sub(doc, '（二）密码安全')
    _body(doc,
        '请勿将账号密码告知他人。统一身份认证用户请妥善保管集团统一账号，本地账号'
        '用户建议首次登录后修改初始密码。')
    _sub(doc, '（三）数据备份')
    _body(doc, '系统数据库实行每日自动备份策略，确保数据安全。如遇数据异常，请联系系统管理员。')

    _h(doc, '八、问题的咨询与反馈')
    _body(doc,
        '系统上线后，用户在系统使用过程中，如遇到系统操作、功能、需求等问题，'
        '可联系项目组成员进行反馈。')
    _body(doc, '联系人：王柏景　[电话]　[邮箱]')

    _h(doc, '九、培训与推广计划')
    _body(doc, '试运行期间，项目组将为研究总院提供现场操作指导和问题答疑。')
    _table(doc, ['阶段', '时间', '内容'], [
        ['试运行', '上线后 X 周内', '研究总院试用，收集反馈意见，持续优化功能'],
        ['培训', '试运行第 X 周', '组织集中操作培训，发放用户操作手册'],
        ['正式推广', '试运行结束后', '面向全公司开放，按部门分批推广']])
    _body(doc, '特此通知。')

    _footer(doc)
    doc.save(path)
    print('OK: ' + path)


# ═══════════════════════════════════════════════════════════

if __name__ == '__main__':
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    v1(os.path.join(OUTPUT_DIR, '新版智能门户上线通知_标准版.docx'))
    v2(os.path.join(OUTPUT_DIR, '新版智能门户上线通知_精简版.docx'))
    v3(os.path.join(OUTPUT_DIR, '新版智能门户上线通知_详细版.docx'))
    print('\n三版 docx 已生成到 docs/ 目录。')
    print('注意：需安装字体 方正小标宋简体、仿宋、黑体、楷体。')
