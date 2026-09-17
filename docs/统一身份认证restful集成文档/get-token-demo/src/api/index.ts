/**
 * 获取用户属性信息
 */
export function getIDPUserAttributes(tokenId: string) {
    // demo并没有安装axios 做一个演示 获取token成功后 调用获取用户属性信息接口（getIDPUserAttributes） 根据返回的用户信息在进行登录逻辑
    // return axios.request({
    //     url: '/authorize/getIDPUserAttributes',
    //     method: 'post',
    //     data: {
    //         tokenId: tokenId
    //     }
    // })

    // 测试方法
    // @ts-ignore
    return new Promise((resolve, reject) => {
        // 模拟延迟，模拟获取用户属性
        setTimeout(() => {
            // 示例返回的数据
            const mockUserData = {
                "data": {
                    "tokenId": "MTI3LjAuMC4x|OWMyNzZkZmI3OGRjYjM5NDZkMjY0YmMyMWFiNGE2MDBiMTE3OTAwZmUwMzkwMzU1YjQ1NWNmN2RlMTc1NDBlMg==|pbE+SW/eiXlpzVG4V8QbA57v7TM=",
                    "attributes": {
                        "spRoleList": [
                            "zhaoyun"
                        ],
                        "uid": "20201125144720612-EEF2-5A66B6EAB",
                        "mail": "zhaoyun@qq.com",
                        "displayName": "赵云",
                        "loginName": "zhaoyun",
                        "secAccValid": 1,
                        "mobile": "15411112222",
                        "employeeNumber": null
                    }
                }
            };

            // 假设请求成功，返回用户数据
            resolve(mockUserData);
            // 如果有错误可以使用 reject
            // reject(new Error('无法获取用户属性'));
        }, 1000);
    });
}
