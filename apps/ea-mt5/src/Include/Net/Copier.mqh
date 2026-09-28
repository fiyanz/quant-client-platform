//+------------------------------------------------------------------+
//|                                                           Copier.mqh |
//|  Client for the platform's own copy-trade endpoint.                |
//|  Replaces the public ntfy.sh relay the copier used before.       |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_COPIER_MQH
#define MACRO_COPIER_MQH

#include "../Crypto/Hmac.mqh"

//--- Transport ----------------------------------------------------------------
// The two endpoints answer with the same shapes the previous pipe-delimited
// format carried, but as JSON: the server is FastAPI, and hand-rolling a parser
// for a text format nobody else reads was not worth it.

#define COPIER_TIMEOUT_MS   4000
#define COPIER_MAX_PAYLOAD  16384

//--- Master side --------------------------------------------------------------

class CCopierPublisher
{
private:
   string            m_baseUrl;
   string            m_masterKey;
   string            m_account;
   string            m_server;
   int               m_timeoutMs;
   string            m_lastError;
   int               m_lastHttp;

public:
   CCopierPublisher(string baseUrl, string masterKey, string account, string server,
                    int timeoutMs = COPIER_TIMEOUT_MS)
   {
      m_baseUrl  = baseUrl;
      m_masterKey = masterKey;
      m_account  = account;
      m_server   = server;
      m_timeoutMs = timeoutMs;
      m_lastError = "";
      m_lastHttp  = 0;
   }

   string LastError() const { return m_lastError; }
   int    LastHttp()  const { return m_lastHttp; }

   //--- Send one signal. Returns true when the server accepted it.
   //---
   //--- A duplicate is reported as success. The server answers 200 with
   //--- created:false when the key is already stored, which is the right answer:
   //--- the outcome the master wanted -- the signal being visible to slaves --
   //--- already holds. Treating it as a failure would make a master retry forever
   //--- on a signal that is in fact delivered.
   bool Send(const string action,
             const string signalKey,
             const string symbol,
             const long   magic,
             const double volume,
             const double sl,
             const double tp,
             const string comment)
   {
      string url = StringFormat("%s/v1/copier/signal?master_account=%s&master_server=%s",
                                m_baseUrl, m_account, m_server);

      // TP/SL are absolute prices rather than distances. The slave may sit on a
      // different broker with different digits and a different spread, and a
      // distance would not survive the crossing.
      string body = StringFormat(
         "{\"signal_key\":\"%s\",\"action\":\"%s\",\"symbol\":\"%s\",\"magic\":%I64d,"
         "\"volume\":%.4f,\"sl\":%s,\"tp\":%s,\"comment\":\"%s\",\"sent_at\":%I64d}",
         EscapeJson(signalKey), EscapeJson(action), EscapeJson(symbol), magic,
         volume, PriceOrNull(sl), PriceOrNull(tp), EscapeJson(comment),
         (long)TimeLocal());

      string headers = StringFormat(
         "Content-Type: application/json\r\nX-Master-Key: %s\r\n", m_masterKey);

      char post[], result[];
      if(!StringToCharArray(body, post, 0, WHOLE_ARRAY, CP_UTF8))
      {
         m_lastError = "Gagal menyiapkan payload";
         return false;
      }
      // getpass-style trailing null would otherwise be sent as part of the body.
      int size = ArraySize(post);
      if(size > 0) ArrayResize(post, size - 1);

      ArrayResize(result, COPIER_MAX_PAYLOAD);
      string respHeaders = "";

      ResetLastError();
      int code = WebRequest("POST", url, headers, m_timeoutMs, post, result, respHeaders);
      m_lastHttp = code;

      if(code != 200)
      {
         m_lastError = StringFormat("Server menolak sinyal (HTTP %d): %s",
                                    code, Shorten(CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8), 160));
         return false;
      }

      m_lastError = "";
      return true;
   }

private:
   string PriceOrNull(const double price)
   {
      // 0 is a legitimate price, so it cannot double as "absent". The server
      // treats null as "no stop set" and 0 as "stop at zero", which is never
      // what a broker means.
      if(price <= 0) return "null";
      return StringFormat("%.5f", price);
   }

   string EscapeJson(const string value)
   {
      string out = value;
      StringReplace(out, "\\", "\\\\");
      StringReplace(out, "\"", "\\\"");
      StringReplace(out, "\n", " ");
      StringReplace(out, "\r", " ");
      StringReplace(out, "\t", " ");
      return out;
   }

   string Shorten(const string text, const int maxLen)
   {
      if(StringLen(text) <= maxLen) return text;
      return StringSubstr(text, 0, maxLen) + "...";
   }
};

//--- Slave side ---------------------------------------------------------------

class CCopierReceiver
{
private:
   string            m_baseUrl;
   string            m_licenseKey;
   string            m_account;
   string            m_server;
   int               m_timeoutMs;
   int               m_cursor;
   string            m_lastError;
   int               m_lastHttp;
   bool              m_allowOpen;

public:
   CCopierReceiver(string baseUrl, string licenseKey, string account, string server,
                   int timeoutMs = COPIER_TIMEOUT_MS)
   {
      m_baseUrl   = baseUrl;
      m_licenseKey = licenseKey;
      m_account   = account;
      m_server    = server;
      m_timeoutMs = timeoutMs;
      m_cursor    = 0;
      m_lastError = "";
      m_lastHttp  = 0;
      m_allowOpen = true;
   }

   string LastError() const { return m_lastError; }
   int    LastHttp()  const { return m_lastHttp; }
   int    Cursor()    const { return m_cursor; }

   void ResetCursor() { m_cursor = 0; }
   void SetAllowOpen(const bool allow) { m_allowOpen = allow; }

   //--- Poll for new signals. Returns false only on a transport failure; an empty
   //--- result with a 200 is the normal idle case and is not an error.
   bool Poll(string &payload)
   {
      string url = StringFormat(
         "%s/v1/copier/signals?master_account=%s&master_server=%s&since=%d&allow_open=%s",
         m_baseUrl, m_account, m_server, m_cursor, m_allowOpen ? "true" : "false");

      string headers = StringFormat("X-License-Key: %s\r\n", m_licenseKey);
      char result[];
      ArrayResize(result, COPIER_MAX_PAYLOAD);
      string respHeaders = "";

      // GET takes no body. MT5 still needs the array argument present -- omitting
      // it is a compile error, so an empty array is passed rather than a null.
      char noBody[];

      ResetLastError();
      int code = WebRequest("GET", url, headers, m_timeoutMs, noBody, result, respHeaders);
      m_lastHttp = code;

      if(code != 200)
      {
         m_lastError = StringFormat("Gagal mengambil sinyal (HTTP %d): %s",
                                    code, Shorten(CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8), 160));
         return false;
      }

      payload = CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8);
      m_lastError = "";
      AdvanceCursor(payload);
      return true;
   }

   //--- Move the cursor past whatever this poll returned.
   //---
   //--- The cursor is only ever moved forward, and only after a successful parse.
   //--- Advancing on a response that failed to parse would silently skip signals
   //--- the client never acted on.
   void AdvanceCursor(const string &payload)
   {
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
   string Shorten(const string text, const int maxLen)
   {
      if(StringLen(text) <= maxLen) return text;
      return StringSubstr(text, 0, maxLen) + "...";
   }
};

//--- Signal key ---------------------------------------------------------------

//--- A stable identity for one instruction, so a retried publish cannot fork
//--- into a second position. Content-addressed rather than derived from a
//--- counter: the same trade re-detected after a terminal restart produces the
//--- same key, and the server's unique constraint rejects it. A counter would
//--- start over and let the duplicate through.
class CCopierSignalKey
{
public:
   static string ForOpen(const long ticket, const string symbol, const double volume,
                         const double sl, const double tp, const datetime openedAt)
   {
      return Build("open", ticket, symbol, volume, sl, tp, openedAt);
   }

   static string ForModify(const long ticket, const double sl, const double tp,
                           const datetime observedAt)
   {
      // observedAt is folded in deliberately: a trailing stop that moves ten
      // times produces ten distinct modifications, and a slave that applied only
      // the first would hold a stop the master already moved on.
      return Build("modify", ticket, "", 0, sl, tp, observedAt);
   }

   static string ForClose(const long ticket, const datetime closedAt)
   {
      return Build("close", ticket, "", 0, 0, 0, closedAt);
   }

private:
   static string Build(const string action, const long ticket, const string symbol,
                       const double volume, const double sl, const double tp,
                       const datetime stamp)
   {
      string seed = StringFormat("%s|%I64d|%s|%.4f|%.5f|%.5f|%I64d",
                                 action, ticket, symbol, volume, sl, tp, (long)stamp);
      uchar bytes[], digest[];
      CHmac::StringToBytes(seed, bytes);
      CHmac::SHA256(bytes, digest);
      // 32 hex chars. Short enough to stay readable in a log, long enough that a
      // collision across one master's stream is not a practical concern.
      return StringSubstr(CHmac::BytesToHex(digest), 0, 32);
   }
};

#endif // MACRO_COPIER_MQH
