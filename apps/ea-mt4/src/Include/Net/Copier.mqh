//+------------------------------------------------------------------+
//|                                                           Copier.mqh |
//|  MT4 client for the platform's own copy-trade endpoint.          |
//|  Replaces the public ntfy.sh relay the copier used before.       |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_COPIER_MQH
#define MACRO_COPIER_MQH

#include "../Crypto/Hmac.mqh"

#define COPIER_TIMEOUT_MS   4000
#define COPIER_MAX_PAYLOAD  16384

//--- Master side --------------------------------------------------------------

class CCopierPublisher {
private:
    string m_baseUrl;
    string m_masterKey;
    string m_account;
    string m_server;
    int    m_timeoutMs;
    string m_lastError;
    int    m_lastHttp;

public:
    CCopierPublisher(string baseUrl, string masterKey, string account, string server,
                     int timeoutMs = COPIER_TIMEOUT_MS) {
        m_baseUrl   = baseUrl;
        m_masterKey = masterKey;
        m_account   = account;
        m_server    = server;
        m_timeoutMs = timeoutMs;
        m_lastError = "";
        m_lastHttp  = 0;
    }

    string LastError() { return m_lastError; }
    int    LastHttp()  { return m_lastHttp; }

    bool Send(const string action, const string signalKey, const string symbol,
              const int magic, const double volume, const double sl, const double tp,
              const string comment) {
        string url = StringFormat("%s/v1/copier/signal?master_account=%s&master_server=%s",
                                  m_baseUrl, m_account, m_server);

        string body = StringFormat(
            "{\"signal_key\":\"%s\",\"action\":\"%s\",\"symbol\":\"%s\",\"magic\":%d,"
            "\"volume\":%.4f,\"sl\":%s,\"tp\":%s,\"comment\":\"%s\",\"sent_at\":%d}",
            EscapeJson(signalKey), EscapeJson(action), EscapeJson(symbol), magic,
            volume, PriceOrNull(sl), PriceOrNull(tp), EscapeJson(comment),
            (int)TimeLocal());

        string headers = StringFormat("Content-Type: application/json\r\nX-Master-Key: %s\r\n",
                                      m_masterKey);

        char postData[], resultData[];
        StringToCharArray(body, postData, 0, WHOLE_ARRAY, CP_UTF8);
        int size = ArraySize(postData);
        if(size > 0) ArrayResize(postData, size - 1);

        ArrayResize(resultData, COPIER_MAX_PAYLOAD);
        string resultHeaders = "";

        ResetLastError();
        int code = WebRequest("POST", url, headers, m_timeoutMs, postData, resultData, resultHeaders);
        m_lastHttp = code;

        if(code != 200) {
            m_lastError = StringFormat("Server menolak sinyal (HTTP %d): %s", code,
                        Shorten(CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8), 160));
            return false;
        }

        m_lastError = "";
        return true;
    }

private:
    string PriceOrNull(const double price) {
        // 0 is a real price, so it cannot double as "absent". The server reads
        // null as "no stop set"; 0 would mean "stop at zero", which no broker
        // intends.
        if(price <= 0) return "null";
        return StringFormat("%.5f", price);
    }

    string EscapeJson(const string value) {
        string out = value;
        StringReplace(out, "\\", "\\\\");
        StringReplace(out, "\"", "\\\"");
        StringReplace(out, "\n", " ");
        StringReplace(out, "\r", " ");
        StringReplace(out, "\t", " ");
        return out;
    }

    string Shorten(const string text, const int maxLen) {
        if(StringLen(text) <= maxLen) return text;
        return StringSubstr(text, 0, maxLen) + "...";
    }
};

//--- Slave side ---------------------------------------------------------------

class CCopierReceiver {
private:
    string m_baseUrl;
    string m_licenseKey;
    string m_account;
    string m_server;
    int    m_timeoutMs;
    int    m_cursor;
    string m_lastError;
    int    m_lastHttp;
    bool   m_allowOpen;

public:
    CCopierReceiver(string baseUrl, string licenseKey, string account, string server,
                    int timeoutMs = COPIER_TIMEOUT_MS) {
        m_baseUrl    = baseUrl;
        m_licenseKey = licenseKey;
        m_account    = account;
        m_server     = server;
        m_timeoutMs  = timeoutMs;
        m_cursor     = 0;
        m_lastError  = "";
        m_lastHttp   = 0;
        m_allowOpen  = true;
    }

    string LastError() { return m_lastError; }
    int    LastHttp()  { return m_lastHttp; }
    int    Cursor()    { return m_cursor; }

    void SetAllowOpen(const bool allow) { m_allowOpen = allow; }

    bool Poll(string &payload) {
        string url = StringFormat(
            "%s/v1/copier/signals?master_account=%s&master_server=%s&since=%d&allow_open=%s",
            m_baseUrl, m_account, m_server, m_cursor, m_allowOpen ? "true" : "false");

        string headers = StringFormat("X-License-Key: %s\r\n", m_licenseKey);

        char resultData[];
        ArrayResize(resultData, COPIER_MAX_PAYLOAD);
        string resultHeaders = "";

        // GET carries no body, but MT4 still needs the argument present.
        char noBody[];

        ResetLastError();
        int code = WebRequest("GET", url, headers, m_timeoutMs, noBody, resultData, resultHeaders);
        m_lastHttp = code;

        if(code != 200) {
            m_lastError = StringFormat("Gagal mengambil sinyal (HTTP %d): %s", code,
                        Shorten(CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8), 160));
            return false;
        }

        payload = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);
        m_lastError = "";
        AdvanceCursor(payload);
        return true;
    }

    //--- Move the cursor forward, and only after a response that parsed. Advancing
    //--- on a failed parse would silently skip signals the client never acted on.
    void AdvanceCursor(const string &payload) {
        int pos = StringFind(payload, "\"cursor\":");
        if(pos < 0) return;

        string tail = StringSubstr(payload, pos + 9);
        int end = StringFind(tail, ",");
        if(end < 0) end = StringFind(tail, "}");
        if(end <= 0) return;

        int next = (int)StringToInteger(StringSubstr(tail, 0, end));
        if(next > m_cursor) m_cursor = next;
    }

private:
    string Shorten(const string text, const int maxLen) {
        if(StringLen(text) <= maxLen) return text;
        return StringSubstr(text, 0, maxLen) + "...";
    }
};

//--- Signal key ---------------------------------------------------------------

//--- Content-addressed, not a counter. A counter restarts with the terminal, so a
//--- position re-announced after a restart would look new and every slave would
//--- open a second one. Hashing the content means the re-announcement produces
//--- the key the server already holds.
class CCopierSignalKey {
public:
    static string ForOpen(const int ticket, const string symbol, const double volume,
                          const double sl, const double tp, const datetime openedAt) {
        return Build("open", ticket, symbol, volume, sl, tp, openedAt);
    }

    static string ForModify(const int ticket, const double sl, const double tp,
                            const datetime observedAt) {
        // observedAt is folded in deliberately: ten trailing steps are ten distinct
        // instructions, and a slave that applied only the first would hold a stop
        // the master has already moved on from.
        return Build("modify", ticket, "", 0, sl, tp, observedAt);
    }

    static string ForClose(const int ticket, const datetime closedAt) {
        return Build("close", ticket, "", 0, 0, 0, closedAt);
    }

private:
    static string Build(const string action, const int ticket, const string symbol,
                        const double volume, const double sl, const double tp,
                        const datetime stamp) {
        string seed = StringFormat("%s|%d|%s|%.4f|%.5f|%.5f|%d",
                                   action, ticket, symbol, volume, sl, tp, (int)stamp);
        uchar bytes[], digest[];
        CHmac::StringToBytes(seed, bytes);
        CHmac::SHA256(bytes, digest);
        return StringSubstr(CHmac::BytesToHex(digest), 0, 32);
    }
};

#endif
