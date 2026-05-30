import {ElNotification  as message} from 'element-plus'
import {Session} from "/@/utils/storage";
import {getWsBaseURL} from "/@/utils/baseUrl";
// @ts-ignore
import socket from '@/types/api/socket'
import {useUserInfo} from "/@/stores/userInfo";

let lastReceiveMessage: Function | null = null;

function teardown() {
    if (websocket.hearbeat_timer) {
        clearInterval(websocket.hearbeat_timer);
        websocket.hearbeat_timer = null;
    }
    if (websocket.reconnect_timer) {
        clearTimeout(websocket.reconnect_timer);
        websocket.reconnect_timer = null;
    }
    if (websocket.websocket) {
        try { websocket.websocket.close(); } catch { /* ignore */ }
        websocket.websocket = null;
    }
    websocket.socket_open = false;
    useUserInfo().setWebSocketState(false);
}

const websocket: socket = {
    websocket: null,
    connectURL: getWsBaseURL(),
    socket_open: false,
    hearbeat_timer: null,
    hearbeat_interval: 2 * 1000,
    is_reonnect: true,
    reconnect_count: 3,
    reconnect_current: 1,
    reconnect_timer: null,
    reconnect_interval: 5 * 1000,
    init: (receiveMessage: Function | null) => {
        if (receiveMessage != null) {
            lastReceiveMessage = receiveMessage
        }
        if (!('WebSocket' in window)) {
            message.warning('浏览器不支持WebSocket')
            return null
        }
        const token = Session.get('token')
        if(!token){
            return null
        }

        teardown();

        const wsUrl = `${getWsBaseURL()}ws/${token}/`
        websocket.websocket = new WebSocket(wsUrl)
        websocket.websocket.onmessage = (e: any) => {
            if (lastReceiveMessage) {
                lastReceiveMessage(e)
            }
        }
        websocket.websocket.onclose = (e: any) => {
            websocket.socket_open = false
            useUserInfo().setWebSocketState(websocket.socket_open);
            if (websocket.is_reonnect) {
                websocket.reconnect_timer = setTimeout(() => {
                    if (websocket.reconnect_current > websocket.reconnect_count) {
                        clearTimeout(websocket.reconnect_timer)
                        websocket.reconnect_timer = null
                        websocket.is_reonnect = false
                        websocket.socket_open = false
                        useUserInfo().setWebSocketState(websocket.socket_open);
                        return
                    }
                    websocket.reconnect_current++
                    websocket.reconnect()
                }, websocket.reconnect_interval)
            }
        }
        websocket.websocket.onopen = function () {
            websocket.socket_open = true
            useUserInfo().setWebSocketState(websocket.socket_open);
            websocket.is_reonnect = true
            websocket.reconnect_current = 1
            if (websocket.reconnect_timer) {
                clearTimeout(websocket.reconnect_timer);
                websocket.reconnect_timer = null;
            }
            websocket.heartbeat()
        }
        websocket.websocket.onerror = function () {
            console.warn('[WebSocket] connection error');
        }
    },
    heartbeat: () => {
        if (websocket.hearbeat_timer) clearInterval(websocket.hearbeat_timer)

        websocket.hearbeat_timer = setInterval(() => {
            let data = {
                token: Session.get('token')
            }
            websocket.send(data)
        }, websocket.hearbeat_interval)
    },
    send: (data: any, callback = null) => {
        if (websocket.websocket && websocket.websocket.readyState === WebSocket.OPEN) {
            websocket.websocket.send(JSON.stringify(data))
            // @ts-ignore
            callback && callback()
        } else {
            if (websocket.hearbeat_timer) {
                clearInterval(websocket.hearbeat_timer)
                websocket.hearbeat_timer = null
            }
            websocket.socket_open = false
            useUserInfo().setWebSocketState(websocket.socket_open);
        }
    },
    close: () => {
        websocket.is_reonnect = false
        teardown();
    },
    reconnect: () => {
        teardown();
        websocket.is_reonnect = true;
        websocket.init(lastReceiveMessage)
    },
}
export default websocket;
