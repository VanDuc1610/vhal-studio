/* HTTPClient.h — HTTP/1.1 client của lõi ESP32, bản vhal (G4b, PROJECT_SPEC 28): chỉ http://, không HTTPS. */
#pragma once
#include "Arduino.h"
#include "WiFiClient.h"

#define HTTPC_ERROR_CONNECTION_REFUSED  (-1)
#define HTTPC_ERROR_SEND_HEADER_FAILED  (-2)
#define HTTPC_ERROR_SEND_PAYLOAD_FAILED (-3)
#define HTTPC_ERROR_NOT_CONNECTED       (-4)
#define HTTPC_ERROR_CONNECTION_LOST     (-5)
#define HTTPC_ERROR_NO_STREAM           (-6)
#define HTTPC_ERROR_NO_HTTP_SERVER      (-7)
#define HTTPC_ERROR_TOO_LESS_RAM        (-8)
#define HTTPC_ERROR_ENCODING            (-9)
#define HTTPC_ERROR_STREAM_WRITE        (-10)
#define HTTPC_ERROR_READ_TIMEOUT        (-11)

typedef enum { HTTP_CODE_OK = 200, HTTP_CODE_CREATED = 201, HTTP_CODE_NO_CONTENT = 204, HTTP_CODE_MOVED_PERMANENTLY = 301,
               HTTP_CODE_FOUND = 302, HTTP_CODE_BAD_REQUEST = 400, HTTP_CODE_NOT_FOUND = 404,
               HTTP_CODE_INTERNAL_SERVER_ERROR = 500 } t_http_codes;

class HTTPClient {
public:
    bool begin(const String &url) { return begin(url.c_str()); }
    bool begin(const char *url);
    bool begin(WiFiClient &client, const String &url) { (void)client; return begin(url.c_str()); }
    bool begin(const char *host, uint16_t port, const char *uri = "/");
    void end();
    void addHeader(const String &name, const String &value);
    void setTimeout(uint16_t ms) { timeout_ = ms; }
    void setConnectTimeout(int32_t ms) { ctimeout_ = ms; }
    void setReuse(bool) { }
    void setUserAgent(const String &ua) { ua_ = ua; }
    int GET() { return sendRequest("GET"); }
    int POST(const String &payload) { return sendRequest("POST", (const uint8_t *)payload.c_str(), payload.length()); }
    int POST(const uint8_t *p, size_t n) { return sendRequest("POST", p, n); }
    int PUT(const String &payload) { return sendRequest("PUT", (const uint8_t *)payload.c_str(), payload.length()); }
    int PATCH(const String &payload) { return sendRequest("PATCH", (const uint8_t *)payload.c_str(), payload.length()); }
    int DELETE_() { return sendRequest("DELETE"); }
    int sendRequest(const char *method, const uint8_t *payload = nullptr, size_t size = 0);
    int sendRequest(const char *method, const String &payload)
    {
        return sendRequest(method, (const uint8_t *)payload.c_str(), payload.length());
    }
    String getString() { return body_; }
    int getSize() { return (int)body_.length(); }
    String header(const char *name);
    bool connected() { return client_.connected(); }
    static String errorToString(int error);
private:
    WiFiClient client_;
    String host_, uri_ = "/", headers_, body_, ua_ = "ESP32HTTPClient", resp_headers_;
    uint16_t port_ = 80, timeout_ = 5000;
    int32_t ctimeout_ = 5000;
    bool https_ = false;
};
