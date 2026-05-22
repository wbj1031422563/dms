"""
SM4加密和SM3签名工具类
实现国密算法，用于IAM数据同步和认证加密
"""
import struct
import hashlib
from typing import Union


class SM4:
    """
    SM4国密加密算法实现
    用于IAM接口数据加密
    """
    
    # SM4算法S盒
    SBOX = [
        0xd6, 0x90, 0xe9, 0xfe, 0xcc, 0xe1, 0x3d, 0xb7, 0x16, 0xb6, 0x14, 0xc2, 0x28, 0xfb, 0x2c, 0x05,
        0x2b, 0x67, 0x9a, 0x76, 0x2a, 0xbe, 0x04, 0xc3, 0xaa, 0x44, 0x13, 0x26, 0x49, 0x86, 0x06, 0x99,
        0x9c, 0x42, 0x50, 0xf4, 0x91, 0xef, 0x98, 0x7a, 0x33, 0x54, 0x0b, 0x43, 0xed, 0xcf, 0xac, 0x62,
        0xe4, 0xb3, 0x1c, 0xa9, 0xc9, 0x08, 0xe8, 0x95, 0x80, 0xdf, 0x94, 0xfa, 0x75, 0x8f, 0x3f, 0xa6,
        0x47, 0x07, 0xa7, 0xfc, 0xf3, 0x73, 0x17, 0xba, 0x83, 0x59, 0x3c, 0x19, 0xe6, 0x85, 0x4f, 0xa8,
        0x68, 0x6b, 0x81, 0xb2, 0x71, 0x64, 0xda, 0x8b, 0xf8, 0xeb, 0x0f, 0x4b, 0x70, 0x56, 0x9d, 0x35,
        0x1e, 0x24, 0x0e, 0x5e, 0x63, 0x58, 0xd1, 0xa2, 0x25, 0x22, 0x7c, 0x3b, 0x01, 0x21, 0x78, 0x87,
        0xd4, 0x00, 0x46, 0x57, 0x9f, 0xd3, 0x27, 0x52, 0x4c, 0x36, 0x02, 0xe7, 0xa0, 0xc4, 0xc8, 0x9e,
        0xea, 0xbf, 0x8a, 0xd2, 0x40, 0xc7, 0x38, 0xb5, 0xa3, 0xf7, 0xf2, 0xce, 0xf9, 0x61, 0x15, 0xa1,
        0xe0, 0xae, 0x5d, 0xa4, 0x9b, 0x34, 0x1a, 0x55, 0xad, 0x93, 0x32, 0x30, 0xf5, 0x8c, 0xb1, 0xe3,
        0x1d, 0xf6, 0xe2, 0x2e, 0x82, 0x66, 0xca, 0x60, 0xc0, 0x29, 0x23, 0xab, 0x0d, 0x53, 0x4e, 0x6f,
        0xd5, 0xdb, 0x37, 0x45, 0xde, 0xfd, 0x8e, 0x2f, 0x03, 0xff, 0x6a, 0x72, 0x6d, 0x6c, 0x5b, 0x51,
        0x8d, 0x1b, 0xaf, 0x92, 0xbb, 0xdd, 0xbc, 0x7f, 0x11, 0xd9, 0x5c, 0x41, 0x1f, 0x10, 0x5a, 0xd8,
        0x0a, 0xc1, 0x31, 0x88, 0xa5, 0xcd, 0x7b, 0xbd, 0x2d, 0x74, 0xd0, 0x12, 0xb8, 0xe5, 0xb4, 0xb0,
        0x89, 0x69, 0x97, 0x4a, 0x0c, 0x96, 0x77, 0x7e, 0x65, 0xb9, 0xf1, 0x09, 0xc5, 0x6e, 0xc6, 0x84,
        0x18, 0xf0, 0x7d, 0xec, 0x3a, 0xdc, 0x4d, 0x20, 0x79, 0xee, 0x5f, 0x3e, 0xd7, 0xcb, 0x39, 0x48,
    ]
    
    # 系统参数FK
    FK = [0xa3b1bac6, 0x56aa3350, 0x677d9197, 0xb27022dc]
    
    # 固定参数CK
    CK = [
        0x00070e15, 0x1c232a31, 0x383f464d, 0x545b6269,
        0x70777e85, 0x8c939aa1, 0xa8afb6bd, 0xc4cbd2d9,
        0xe0e7eef5, 0xfc030a11, 0x181f262d, 0x343b4249,
        0x50575e65, 0x6c737a81, 0x888f969d, 0xa4abb2b9,
        0xc0c7ced5, 0xdce3eaf1, 0xf8ff060d, 0x141b2229,
        0x30373e45, 0x4c535a61, 0x686f767d, 0x848b9299,
        0xa0a7aeb5, 0xbcc3cad1, 0xd8dfe6ed, 0xf4fb0209,
        0x10171e25, 0x2c333a41, 0x484f565d, 0x646b7279,
    ]
    
    def __init__(self, key: bytes):
        """
        初始化SM4加密器
        :param key: 16字节密钥
        """
        if len(key) != 16:
            raise ValueError("SM4密钥必须是16字节")
        self.key = key
        self.round_keys = self._key_expansion(key)
    
    @staticmethod
    def _rotl(x: int, n: int) -> int:
        """循环左移"""
        return ((x << n) | (x >> (32 - n))) & 0xffffffff
    
    @staticmethod
    def _byte_to_uint32(b: bytes) -> int:
        """字节转32位整数"""
        return struct.unpack('>I', b)[0]
    
    @staticmethod
    def _uint32_to_byte(n: int) -> bytes:
        """32位整数转字节"""
        return struct.pack('>I', n)
    
    def _tau(self, x: int) -> int:
        """非线性变换τ"""
        b = self._uint32_to_byte(x)
        result = bytes([self.SBOX[b[0]], self.SBOX[b[1]], self.SBOX[b[2]], self.SBOX[b[3]]])
        return self._byte_to_uint32(result)
    
    def _t(self, x: int) -> int:
        """合成变换T"""
        tau_result = self._tau(x)
        return tau_result ^ self._rotl(tau_result, 2) ^ self._rotl(tau_result, 10) ^ self._rotl(tau_result, 18) ^ self._rotl(tau_result, 24)
    
    def _t_prime(self, x: int) -> int:
        """合成变换T'（用于密钥扩展）"""
        tau_result = self._tau(x)
        return tau_result ^ self._rotl(tau_result, 13) ^ self._rotl(tau_result, 23)
    
    def _key_expansion(self, key: bytes) -> list:
        """密钥扩展"""
        K = [self._byte_to_uint32(key[i*4:(i+1)*4]) ^ self.FK[i] for i in range(4)]
        round_keys = []
        
        for i in range(32):
            K.append(K[i] ^ self._t_prime(K[i+1] ^ K[i+2] ^ K[i+3] ^ self.CK[i]))
            round_keys.append(K[i+4])
        
        return round_keys
    
    def _encrypt_block(self, block: bytes) -> bytes:
        """加密单个块"""
        X = [self._byte_to_uint32(block[i*4:(i+1)*4]) for i in range(4)]
        
        for i in range(32):
            X.append(X[i] ^ self._t(X[i+1] ^ X[i+2] ^ X[i+3] ^ self.round_keys[i]))
        
        return (self._uint32_to_byte(X[35]) + self._uint32_to_byte(X[34]) + 
                self._uint32_to_byte(X[33]) + self._uint32_to_byte(X[32]))
    
    def _decrypt_block(self, block: bytes) -> bytes:
        """
        解密单个块
        密文块字节序与加密输出一致：X35, X34, X33, X32（每字 4 字节大端）
        逆向递推：X[i] = X[i+4] XOR T(X[i+1] XOR X[i+2] XOR X[i+3] XOR rk[i])
        """
        X = [0] * 36
        # 与 _encrypt_block 输出顺序一致：pack(X[35])||pack(X[34])||pack(X[33])||pack(X[32])
        X[35] = self._byte_to_uint32(block[0:4])
        X[34] = self._byte_to_uint32(block[4:8])
        X[33] = self._byte_to_uint32(block[8:12])
        X[32] = self._byte_to_uint32(block[12:16])
        for i in range(31, -1, -1):
            X[i] = X[i + 4] ^ self._t(
                X[i + 1] ^ X[i + 2] ^ X[i + 3] ^ self.round_keys[i]
            )
        return (
            self._uint32_to_byte(X[0])
            + self._uint32_to_byte(X[1])
            + self._uint32_to_byte(X[2])
            + self._uint32_to_byte(X[3])
        )
    
    @staticmethod
    def _pkcs7_padding(data: bytes) -> bytes:
        """PKCS7填充"""
        pad_len = 16 - (len(data) % 16)
        return data + bytes([pad_len] * pad_len)
    
    @staticmethod
    def _pkcs7_unpadding(data: bytes) -> bytes:
        """PKCS7去除填充"""
        pad_len = data[-1]
        return data[:-pad_len]
    
    def encrypt(self, plaintext: Union[str, bytes]) -> bytes:
        """
        加密
        :param plaintext: 明文
        :return: 密文（十六进制字符串的字节形式）
        """
        if isinstance(plaintext, str):
            plaintext = plaintext.encode('utf-8')
        
        padded = self._pkcs7_padding(plaintext)
        ciphertext = b''
        
        for i in range(0, len(padded), 16):
            ciphertext += self._encrypt_block(padded[i:i+16])
        
        return ciphertext
    
    def decrypt(self, ciphertext: bytes) -> bytes:
        """
        解密
        :param ciphertext: 密文
        :return: 明文
        """
        if len(ciphertext) % 16 != 0:
            raise ValueError("密文长度必须是16的倍数")
        
        plaintext = b''
        
        for i in range(0, len(ciphertext), 16):
            plaintext += self._decrypt_block(ciphertext[i:i+16])
        
        return self._pkcs7_unpadding(plaintext)
    
    def encrypt_to_hex(self, plaintext: Union[str, bytes]) -> str:
        """加密并返回十六进制字符串"""
        return self.encrypt(plaintext).hex()
    
    def decrypt_from_hex(self, ciphertext_hex: str) -> bytes:
        """从十六进制字符串解密"""
        return self.decrypt(bytes.fromhex(ciphertext_hex))


class SM3:
    """
    SM3国密哈希算法实现
    用于IAM接口签名验证
    """
    
    # 初始值IV
    IV = [
        0x7380166f, 0x4914b2b9, 0x172442d7, 0xda8a0600,
        0xa96f30bc, 0x163138aa, 0xe38dee4d, 0xb0fb0e4e,
    ]
    
    @staticmethod
    def _rotl(x: int, n: int) -> int:
        """循环左移"""
        return ((x << n) | (x >> (32 - n))) & 0xffffffff
    
    @staticmethod
    def _t(j: int) -> int:
        """常量Tj"""
        return 0x79cc4519 if j < 16 else 0x7a879d8a
    
    @staticmethod
    def _ff(x: int, y: int, z: int, j: int) -> int:
        """布尔函数FFj"""
        if j < 16:
            return x ^ y ^ z
        return (x & y) | (x & z) | (y & z)
    
    @staticmethod
    def _gg(x: int, y: int, z: int, j: int) -> int:
        """布尔函数GGj"""
        if j < 16:
            return x ^ y ^ z
        return (x & y) | ((~x) & z)
    
    @staticmethod
    def _p0(x: int) -> int:
        """置换函数P0"""
        return x ^ SM3._rotl(x, 9) ^ SM3._rotl(x, 17)
    
    @staticmethod
    def _p1(x: int) -> int:
        """置换函数P1"""
        return x ^ SM3._rotl(x, 15) ^ SM3._rotl(x, 23)
    
    @staticmethod
    def _message_padding(message: bytes) -> bytes:
        """消息填充"""
        length = len(message)
        message += b'\x80'
        message += b'\x00' * ((56 - (length + 1) % 64) % 64)
        message += struct.pack('>Q', length * 8)
        return message
    
    @staticmethod
    def _message_expansion(block: bytes) -> list:
        """消息扩展"""
        W = [struct.unpack('>I', block[i*4:(i+1)*4])[0] for i in range(16)]
        
        for j in range(16, 68):
            W.append(SM3._p1(W[j-16] ^ W[j-9] ^ SM3._rotl(W[j-3], 15)) ^ SM3._rotl(W[j-13], 7) ^ W[j-6])
        
        W_prime = [W[j] ^ W[j+4] for j in range(64)]
        
        return W, W_prime
    
    @staticmethod
    def _cf(v: list, block: bytes) -> list:
        """压缩函数"""
        W, W_prime = SM3._message_expansion(block)
        
        a, b, c, d, e, f, g, h = v
        
        for j in range(64):
            ss1 = SM3._rotl((SM3._rotl(a, 12) + e + SM3._rotl(SM3._t(j), j % 32)) & 0xffffffff, 7)
            ss2 = ss1 ^ SM3._rotl(a, 12)
            tt1 = (SM3._ff(a, b, c, j) + d + ss2 + W_prime[j]) & 0xffffffff
            tt2 = (SM3._gg(e, f, g, j) + h + ss1 + W[j]) & 0xffffffff
            d = c
            c = SM3._rotl(b, 9)
            b = a
            a = tt1
            h = g
            g = SM3._rotl(f, 19)
            f = e
            e = SM3._p0(tt2)
        
        return [a ^ v[0], b ^ v[1], c ^ v[2], d ^ v[3],
                e ^ v[4], f ^ v[5], g ^ v[6], h ^ v[7]]
    
    @staticmethod
    def hash(message: Union[str, bytes]) -> str:
        """
        计算SM3哈希值
        :param message: 消息
        :return: 64位十六进制字符串
        """
        if isinstance(message, str):
            message = message.encode('utf-8')
        
        message = SM3._message_padding(message)
        v = SM3.IV.copy()
        
        for i in range(0, len(message), 64):
            v = SM3._cf(v, message[i:i+64])
        
        return ''.join([format(x, '08x') for x in v])


def sm4_encrypt(plaintext: Union[str, bytes], key: str) -> str:
    """
    SM4加密便捷函数
    :param plaintext: 明文
    :param key: 16位密钥字符串
    :return: 十六进制密文
    """
    sm4 = SM4(key.encode('utf-8')[:16].ljust(16, b'\0'))
    return sm4.encrypt_to_hex(plaintext)


def sm4_decrypt(ciphertext_hex: str, key: str) -> str:
    """
    SM4解密便捷函数
    :param ciphertext_hex: 十六进制密文
    :param key: 16位密钥字符串
    :return: 明文字符串
    """
    sm4 = SM4(key.encode('utf-8')[:16].ljust(16, b'\0'))
    return sm4.decrypt_from_hex(ciphertext_hex).decode('utf-8')


def sm3_hash(message: Union[str, bytes]) -> str:
    """
    SM3哈希便捷函数
    :param message: 消息
    :return: 64位十六进制哈希值
    """
    return SM3.hash(message)


def generate_signature(params: dict, key: str) -> str:
    """
    生成签名
    将参数按key排序后拼接，再进行SM3哈希
    :param params: 参数字典
    :param key: 签名密钥
    :return: 签名字符串
    """
    sorted_params = sorted(params.items(), key=lambda x: x[0])
    sign_str = '&'.join([f"{k}={v}" for k, v in sorted_params if v is not None])
    sign_str += f"&key={key}"
    return sm3_hash(sign_str)


def verify_signature(params: dict, signature: str, key: str) -> bool:
    """
    验证签名
    :param params: 参数字典
    :param signature: 签名
    :param key: 签名密钥
    :return: 是否验证通过
    """
    return generate_signature(params, key) == signature
