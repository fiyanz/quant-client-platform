//+------------------------------------------------------------------+
//|                                                  LicenseClient.mqh |
//|  MQL5 port of apps/ea-mt4/src/Include/License/LicenseClient.mqh   |
//|  License Validation Protocol v1.                                  |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_LICENSECLIENT_MQH
#define MACRO_LICENSECLIENT_MQH

#include "../Crypto/Hmac.mqh"
#include "../Net/Http.mqh"
#include "../Util/Logger.mqh"

enum LicenseStatus
{
   LIC_VALID   = 0,
   LIC_GRACE   = 1,
   LIC_INVALID = 2,
   LIC_PENDING = 3
};

class CLicenseClient
{
private:
   string m_apiUrl;
   string m_licenseKey;
   string m_eaVersion;
   int    m_graceHours;

   LicenseStatus m_status;
   datetime      m_lastValidation;
   datetime      m_expiresAt;
   int           m_serverGraceHours;
   string        m_minVersion;
   bool          m_killSwitch;
   int           m_nonceCounter;

   CLogger     *m_log;
   CHttpClient *m_http;

   string ExtractJSON(string json, string key, bool isString = true)
   {
      string searchKey = "\"" + key + "\":";
      int pos = StringFind(json, searchKey);
      if(pos < 0) return "";
      pos += StringLen(searchKey);

      while(pos < StringLen(json) &&
            (StringSubstr(json, pos, 1) == " " || StringSubstr(json, pos, 1) == "\t")) pos++;

      if(isString)
      {
         if(StringSubstr(json, pos, 1) == "\"") pos++;
         int endPos = StringFind(json, "\"", pos);
         if(endPos < 0) return "";
         return StringSubstr(json, pos, endPos - pos);
      }
      int endPos1 = StringFind(json, ",", pos);
      int endPos2 = StringFind(json, "}", pos);
      int endPos = endPos1;
      if(endPos < 0 || (endPos2 > 0 && endPos2 < endPos)) endPos = endPos2;
      if(endPos < 0) return "";
      return StringSubstr(json, pos, endPos - pos);
   }

public:
   CLicenseClient(string apiUrl, string licenseKey, string eaVersion, int graceHours = 24)
   {
      m_apiUrl = apiUrl;
      m_licenseKey = licenseKey;
      m_eaVersion = eaVersion;
      m_graceHours = graceHours;

      m_status = LIC_PENDING;
      m_lastValidation = 0;
      m_expiresAt = 0;
      m_serverGraceHours = graceHours;
      m_minVersion = "";
      m_killSwitch = false;
      m_nonceCounter = 0;

      m_log = new CLogger("License", LOG_INFO);
      m_http = new CHttpClient(m_apiUrl);
   }

   ~CLicenseClient()
   {
      delete m_log;
      delete m_http;
   }

   // Avoids MathSrand()/MathRand() on purpose: those share one global PRNG with
   // the trading logic, so re-seeding per call both makes the nonce predictable
   // and corrupts EA randomness. SHA-256 over independent runtime values plus a
   // monotonic counter avoids both problems.
   string GenerateNonce()
   {
      m_nonceCounter++;
      string seed = IntegerToString(GetTickCount()) + "|" +
                    IntegerToString(TimeLocal()) + "|" +
                    IntegerToString(TimeGMT()) + "|" +
                    IntegerToString(PositionsTotal()) + "|" +
                    IntegerToString(OrdersHistoryTotal()) + "|" +
                    IntegerToString(m_nonceCounter);

      uchar seedBytes[], digest[];
      CHmac::StringToBytes(seed, seedBytes);
      CHmac::SHA256(seedBytes, digest);
      ArrayResize(digest, 16); // -> 32 hex chars (protocol minimum is 12)
      return CHmac::BytesToHex(digest);
   }

   // Protocol v2. Stable across restarts by construction: both inputs are fixed
   // for a given installation. A random per-start id would burn a new activation
   // slot on every reboot and lock the client out of their own EA.
   string DeriveTerminalId()
   {
      string seed = TerminalInfoString(TERMINAL_DATA_PATH) + "|" + AccountInfoString(ACCOUNT_SERVER);
      uchar seedBytes[], digest[];
      CHmac::StringToBytes(seed, seedBytes);
      CHmac::SHA256(seedBytes, digest);
      return StringSubstr(CHmac::BytesToHex(digest), 0, 32);
   }

   LicenseStatus Validate()
   {
      long account = AccountInfoInteger(ACCOUNT_LOGIN);
      if(account <= 0)
      {
         m_log.Error("Invalid account number");
         return LIC_INVALID;
      }

      if(StringLen(m_licenseKey) < 8 || m_licenseKey == "TRIAL")
      {
         m_log.Error("License key not configured. Set InpLicenseKey in the EA inputs.");
         return LIC_INVALID;
      }

      string nonce = GenerateNonce();
      long timestamp = TimeCurrent();
      string server = AccountInfoString(ACCOUNT_SERVER);
      string company = AccountInfoString(ACCOUNT_COMPANY);

      string terminalId = DeriveTerminalId();
      string message = IntegerToString(account) + "|" + IntegerToString(timestamp) + "|" +
                       nonce + "|" + server + "|" + company + "|" + m_eaVersion + "|" + terminalId;
      string signature = CHmac::ComputeHMAC(m_licenseKey, message);

      string jsonBody = "{\"account\":" + IntegerToString(account) +
                        ",\"timestamp\":" + IntegerToString(timestamp) +
                        ",\"nonce\":\"" + nonce + "\"" +
                        ",\"server\":\"" + server + "\"" +
                        ",\"company\":\"" + company + "\"" +
                        ",\"ea_version\":\"" + m_eaVersion + "\"" +
                        ",\"terminal_id\":\"" + terminalId + "\"}";

      // Protocol v2 carries the request signature in this header.
      string headers = "X-Signature: " + signature + "\r\n";

      string response;
      int httpCode;

      if(!m_http.Post("/v1/license/validate", jsonBody, headers, response, httpCode))
      {
         string detail = m_http.LastError();
         if(detail != "")
            m_log.Warn("API request failed (" + IntegerToString(httpCode) + "): " + detail);
         else
            m_log.Warn("API request failed. HTTP code: " + IntegerToString(httpCode));

         // Fail closed for new entries while still managing open positions for
         // the duration of the grace window.
         if(m_lastValidation > 0)
         {
            int hoursSinceLastValid = (int)((TimeCurrent() - m_lastValidation) / 3600);
            if(hoursSinceLastValid <= m_serverGraceHours)
            {
               m_status = LIC_GRACE;
               m_log.Info("Operating in GRACE period. Hours remaining: " +
                          IntegerToString(m_serverGraceHours - hoursSinceLastValid));
               return m_status;
            }
         }
         m_status = LIC_INVALID;
         return m_status;
      }

      string resStatus     = ExtractJSON(response, "status", true);
      string resExpiresAt  = ExtractJSON(response, "expires_at", false);
      string resGraceHours = ExtractJSON(response, "grace_hours", false);
      string resNonce      = ExtractJSON(response, "nonce", true);
      string resServerTime = ExtractJSON(response, "server_time", false);
      string resSignature  = ExtractJSON(response, "signature", true);
      string resKillSwitch = ExtractJSON(response, "kill_switch", false);
      string resMinVersion = ExtractJSON(response, "min_version", true);

      if(resNonce != nonce)
      {
         m_log.Error("Nonce mismatch. Possible replay attack.");
         m_status = LIC_INVALID;
         return m_status;
      }

      if(resStatus == "" || resSignature == "")
      {
         m_log.Error("Malformed license response (missing status or signature).");
         m_status = LIC_INVALID;
         return m_status;
      }

      // The server signs the reply with the license key, so an unverified body
      // could be forged by anything able to intercept it. Rebuild the canonical
      // message from the values exactly as they appear on the wire.
      string resMessage = resStatus + "|" + resExpiresAt + "|" + resGraceHours + "|" +
                          resNonce + "|" + resServerTime;
      if(CHmac::ComputeHMAC(m_licenseKey, resMessage) != resSignature)
      {
         m_log.Error("Response signature mismatch. The reply may have been tampered with.");
         m_status = LIC_INVALID;
         return m_status;
      }

      if(resStatus == "valid")
      {
         m_status = LIC_VALID;
         m_lastValidation = TimeCurrent();
         m_expiresAt = (datetime)StringToInteger(resExpiresAt);
         m_serverGraceHours = (int)StringToInteger(resGraceHours);
         m_killSwitch = (resKillSwitch == "true");
         m_minVersion = resMinVersion;
         m_log.Info("License validation successful.");
      }
      else if(resStatus == "version_too_old")
      {
         m_status = LIC_INVALID;
         m_log.Error("EA version " + m_eaVersion + " is outdated. Minimum required: " + resMinVersion);
      }
      else if(resStatus == "activation_limit_reached")
      {
         m_status = LIC_INVALID;
         // The operator can free a slot, so the message has to say who to ask
         // rather than leaving the client staring at an opaque failure.
         m_log.Error("This license is already in use on the maximum number of terminals. Contact your administrator to free a slot, or to raise the limit.");
      }
      else if(resStatus == "not_started")
      {
         m_status = LIC_INVALID;
         m_log.Error("License is not active yet. Check the start date on your account.");
      }
      else
      {
         m_status = LIC_INVALID;
         m_log.Error("License invalid. Status: " + resStatus);
      }

      return m_status;
   }

   bool CanTrade()
   {
      if(m_killSwitch) return false;
      return (m_status == LIC_VALID || m_status == LIC_GRACE);
   }

   string MinVersion() const { return m_minVersion; }
};

#endif // MACRO_LICENSECLIENT_MQH
