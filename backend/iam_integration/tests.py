"""
IAM 统一身份认证集成模块测试
"""
from django.test import TestCase


class IAMCryptoTestCase(TestCase):
    """SM4/SM3加密测试"""
    
    def test_sm4_encrypt_decrypt(self):
        """测试SM4加解密"""
        from .crypto import SM4, sm4_encrypt, sm4_decrypt
        
        key = 'JLB6L6MJVIT5Z7IL'
        plaintext = 'Hello, IAM!'
        
        # 加密
        ciphertext = sm4_encrypt(plaintext, key)
        self.assertIsNotNone(ciphertext)
        self.assertTrue(len(ciphertext) > 0)
        
        # 解密
        decrypted = sm4_decrypt(ciphertext, key)
        self.assertEqual(decrypted, plaintext)
    
    def test_sm3_hash(self):
        """测试SM3哈希"""
        from .crypto import sm3_hash
        
        message = 'Hello, SM3!'
        hash_value = sm3_hash(message)
        
        self.assertEqual(len(hash_value), 64)  # SM3输出256位=64个十六进制字符
        self.assertEqual(hash_value, sm3_hash(message))  # 相同输入产生相同输出


class IAMAuthServiceTestCase(TestCase):
    """IAM认证服务测试"""
    
    def test_get_logout_url(self):
        """测试获取登出URL"""
        from .auth_service import iam_auth_service
        
        logout_url = iam_auth_service.get_logout_url('https://example.com/login/')
        
        self.assertIn('https://', logout_url)
        self.assertIn('GLO', logout_url)
        self.assertIn('redirctToUrl', logout_url)
