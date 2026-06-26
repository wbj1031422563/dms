# -*- coding: utf-8 -*-
"""IAM 登录策略兼容模块"""

def client_pwd_change_count(user) -> int:
    """返回用户密码修改次数，用于前端判断是否强制修改密码"""
    return getattr(user, "pwd_change_count", 0)
