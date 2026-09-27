//+------------------------------------------------------------------+
//|                                                           Http.mqh |
//|  MQL5 port of apps/ea-mt4/src/Include/Net/Http.mqh               |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_HTTP_MQH
#define MACRO_HTTP_MQH

class CHttpClient
{
private:
   string m_baseUrl;
   int    m_timeoutMs;
   string m_lastError;

public:
   CHttpClient(string baseUrl, int timeoutMs = 5000)
   {
      m_baseUrl = baseUrl;
      m_timeoutMs = timeoutMs;
      m_lastError = "";
   }

   // Returns true only for a 2xx response. `httpCode` receives the HTTP status,
   // or a negative value when the request never reached the server.
   bool Post(string path, string jsonBody, string extraHeaders, string &response, int &httpCode)
   {
      char postData[];
      char resultData[];
      string resultHeaders = "";

      StringToCharArray(jsonBody, postData, 0, WHOLE_ARRAY, CP_UTF8);
      if(ArraySize(postData) > 0) ArrayResize(postData, ArraySize(postData) - 1);

      string url = m_baseUrl + path;
      string headers = "Content-Type: application/json\r\n" + extraHeaders;

      // WebRequest cannot run in the Strategy Tester, and the URL must be
      // whitelisted under Tools > Options > Expert Advisors.
      ResetLastError();
      httpCode = WebRequest("POST", url, headers, m_timeoutMs, postData, resultData, resultHeaders);

      m_lastError = "";
      if(httpCode == -1)
      {
         // MQL5 uses -1 for a transport failure; on error the description comes
         // back in the headers argument, which the MQL4 port simply discarded.
         m_lastError = StringFormat("WebRequest transport error %d: %s", GetLastError(), resultHeaders);
         response = "";
         return false;
      }
      if(httpCode == 0)
      {
         m_lastError = StringFormat("WebRequest failed %d: %s", GetLastError(), resultHeaders);
         response = "";
         return false;
      }

      if(ArraySize(resultData) > 0)
         response = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);
      else
         response = "";

      return (httpCode >= 200 && httpCode < 300);
   }

   string LastError() const { return m_lastError; }
};

#endif // MACRO_HTTP_MQH
