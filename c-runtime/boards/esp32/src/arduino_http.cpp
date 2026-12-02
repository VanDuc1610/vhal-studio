/* arduino_http.cpp — HTTPClient (http://) trên WiFiClient (G4b, PROJECT_SPEC 28). */
#include <stdio.h>
#include "HTTPClient.h"
#include "vhal_port.h"

bool HTTPClient::begin(const char *url)
{
    String u(url ? url : "");
    https_ = false;
    if (u.startsWith("https://")) {
        https_ = true;
        vhal_warn_once("http:https", "HTTPClient: HTTPS chua co trong mo phong (dung http://)");
        return false;
    }
    if (u.startsWith("http://")) u = u.substring(7);
    int slash = u.indexOf('/');
    String hostport = slash < 0 ? u : u.substring(0, (unsigned)slash);
    uri_ = slash < 0 ? String("/") : u.substring((unsigned)slash);
    int colon = hostport.indexOf(':');
    host_ = colon < 0 ? hostport : hostport.substring(0, (unsigned)colon);
    port_ = colon < 0 ? 80 : (uint16_t)hostport.substring((unsigned)colon + 1).toInt();
    headers_ = "";
    return host_.length() > 0;
}

bool HTTPClient::begin(const char *host, uint16_t port, const char *uri)
{
    host_ = host ? host : "";
    port_ = port;
    uri_ = uri ? uri : "/";
    headers_ = "";
    https_ = false;
    return host_.length() > 0;
}

void HTTPClient::end() { client_.stop(); }

void HTTPClient::addHeader(const String &name, const String &value)
{
    headers_ += name + ": " + value + "\r\n";
}

static bool read_line(WiFiClient &c, String &out, unsigned long timeout_ms)
{
    unsigned long t0 = millis();
    out = "";
    for (;;) {
        if (c.available()) {
            int ch = c.read();
            if (ch == '\n') return true;
            if (ch != '\r') out += (char)ch;
            t0 = millis();
        } else if (!c.connected()) {
            return out.length() > 0;
        } else if (millis() - t0 > timeout_ms) {
            return false;
        } else {
            delay(1);
        }
    }
}

int HTTPClient::sendRequest(const char *method, const uint8_t *payload, size_t size)
{
    if (https_) return HTTPC_ERROR_CONNECTION_REFUSED;
    body_ = "";
    resp_headers_ = "";
    if (!client_.connect(host_.c_str(), port_, ctimeout_)) return HTTPC_ERROR_CONNECTION_REFUSED;
    String req = String(method) + " " + uri_ + " HTTP/1.1\r\nHost: " + host_ + "\r\nUser-Agent: " + ua_ +
                 "\r\nConnection: close\r\n" + headers_;
    if (payload) req += "Content-Length: " + String((unsigned long)size) + "\r\n";
    req += "\r\n";
    if (client_.write((const uint8_t *)req.c_str(), req.length()) != req.length()) return HTTPC_ERROR_SEND_HEADER_FAILED;
    if (payload && size && client_.write(payload, size) != size) return HTTPC_ERROR_SEND_PAYLOAD_FAILED;
    String line;
    if (!read_line(client_, line, timeout_)) return HTTPC_ERROR_READ_TIMEOUT;
    int sp = line.indexOf(' ');
    if (!line.startsWith("HTTP/") || sp < 0) return HTTPC_ERROR_NO_HTTP_SERVER;
    int code = (int)line.substring((unsigned)sp + 1).toInt();
    long clen = -1;
    for (;;) {
        if (!read_line(client_, line, timeout_)) return HTTPC_ERROR_READ_TIMEOUT;
        if (line.length() == 0) break;
        resp_headers_ += line + "\n";
        String low = line;
        low.toLowerCase();
        if (low.startsWith("content-length:")) clen = line.substring(15).toInt();
    }
    unsigned long t0 = millis();
    while ((clen < 0 || (long)body_.length() < clen) && millis() - t0 < timeout_) {
        if (client_.available()) {
            body_ += (char)client_.read();
            t0 = millis();
        } else if (!client_.connected()) {
            break;
        } else {
            delay(1);
        }
    }
    client_.stop();
    return code;
}

String HTTPClient::header(const char *name)
{
    String want = String(name) + ":";
    want.toLowerCase();
    int pos = 0;
    while (pos < (int)resp_headers_.length()) {
        int nl = resp_headers_.indexOf('\n', (unsigned)pos);
        if (nl < 0) nl = (int)resp_headers_.length();
        String l = resp_headers_.substring((unsigned)pos, (unsigned)nl), low = l;
        low.toLowerCase();
        if (low.startsWith(want)) {
            String v = l.substring(want.length());
            v.trim();
            return v;
        }
        pos = nl + 1;
    }
    return String("");
}

String HTTPClient::errorToString(int error)
{
    switch (error) {
    case HTTPC_ERROR_CONNECTION_REFUSED: return "connection refused";
    case HTTPC_ERROR_SEND_HEADER_FAILED: return "send header failed";
    case HTTPC_ERROR_SEND_PAYLOAD_FAILED: return "send payload failed";
    case HTTPC_ERROR_NOT_CONNECTED: return "not connected";
    case HTTPC_ERROR_CONNECTION_LOST: return "connection lost";
    case HTTPC_ERROR_NO_HTTP_SERVER: return "no HTTP server";
    case HTTPC_ERROR_READ_TIMEOUT: return "read Timeout";
    default: return String();
    }
}
