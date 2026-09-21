//+------------------------------------------------------------------+
//|                                                         Http.mqh |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_HTTP_MQH
#define MACRO_HTTP_MQH

class CHttpClient {
private:
    string m_baseUrl;
    int    m_timeoutMs;

public:
    CHttpClient(string baseUrl, int timeoutMs = 5000) {
        m_baseUrl = baseUrl;
        m_timeoutMs = timeoutMs;
    }

    bool Post(string path, string jsonBody, string extraHeaders, string &response, int &httpCode) {
        char postData[];
        char resultData[];
        string resultHeaders;

        StringToCharArray(jsonBody, postData, 0, WHOLE_ARRAY, CP_UTF8);
        if(ArraySize(postData) > 0) ArrayResize(postData, ArraySize(postData)-1);

        string url = m_baseUrl + path;
        string headers = "Content-Type: application/json\r\n" + extraHeaders;

        httpCode = WebRequest("POST", url, headers, m_timeoutMs, postData, resultData, resultHeaders);

        if(ArraySize(resultData) > 0) {
            response = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);
        } else {
            response = "";
        }

        return (httpCode >= 200 && httpCode < 300);
    }
};

#endif
