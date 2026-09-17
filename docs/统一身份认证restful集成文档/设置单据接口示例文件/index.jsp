<%@ page language="java" contentType="text/html; charset=UTF-8"
         pageEncoding="UTF-8"%>
<font size="5"color="blue" ><b>loading......</b></font>
<script src="jquery/jquery.min.js"></script>
<script src="bootstrap/js/bootstrap.min.js"></script>
<script type="text/javascript">
    $.ajax({
      type:"GET",
      async:"false",
      url: "/detect/proxy",
      complete: function (xhr, data) {
        var wpoInfo = {
          // 服务器端时间
          "date"  : xhr.getResponseHeader( 'Date' ),
          // 如果开启了gzip，会返回这个东西
          "contentEncoding"  : xhr.getResponseHeader( 'Content-Encoding' ),
          // keep-alive ？ close？
          "connection"  : xhr.getResponseHeader( 'Connection' ),
          // 响应长度
          "contentLength"  : xhr.getResponseHeader( 'Content-Length' ),
          // 服务器类型，apache？lighttpd？
          "server"  : xhr.getResponseHeader( 'Server' ),
          "vary"  : xhr.getResponseHeader( 'Vary' ),
          "transferEncoding"  : xhr.getResponseHeader( 'Transfer-Encoding' ),
          // text/html ? text/xml?
          "contentType"  : xhr.getResponseHeader( 'Content-Type' ),
          "cacheControl"  : xhr.getResponseHeader( 'Cache-Control' ),
          // 生命周期？
          "exprires"  : xhr.getResponseHeader( 'Exprires' ),
          "lastModified"  : xhr.getResponseHeader( 'Last-Modified' ),
          "AppHub" : xhr.getResponseHeader('AppHub')
        };
        var apphub = false;
        apphub = xhr.getResponseHeader('AppHub');
        if (!apphub) {
          $.ajax({
            type: "GET",
            async: false,
            url: "${bamUrl}/idp/restful/setIDPCookie?appId=restful&jsonpCallback=ddd&tokenId="+"${tokenId}"+"&remoteIp="+"${ip}",
            dataType: "jsonp",
            jsonp: "callback",//传递给请求处理程序或页面的，用以获得jsonp回调函数名的参数名(一般默认为:callback)
            jsonpCallback:"ddd",//自定义的jsonp回调函数名称，默认为jQuery自动生成的随机函数名，也可以写"?"，jQuery会自动为你处理数据
            success: function(json) {
              window.location.href="${apphubUrl}"+"/index";
            }
          });
        } else {
          window.location.href ="${apphubUrl}"+"/index";
        }
      }
    });
</script>
