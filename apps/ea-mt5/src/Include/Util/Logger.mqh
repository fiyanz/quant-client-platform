//+------------------------------------------------------------------+
//|                                                         Logger.mqh |
//|  MQL5 port of apps/ea-mt4/src/Include/Util/Logger.mqh            |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_LOGGER_MQH
#define MACRO_LOGGER_MQH

enum LogLevel
{
   LOG_DEBUG = 0,
   LOG_INFO  = 1,
   LOG_WARN  = 2,
   LOG_ERROR = 3
};

class CLogger
{
private:
   string m_prefix;
   LogLevel m_minLevel;

public:
   CLogger(string prefix, LogLevel minLevel = LOG_INFO)
   {
      m_prefix = prefix;
      m_minLevel = minLevel;
   }

   void Debug(string msg) { if(m_minLevel <= LOG_DEBUG) Print("[DEBUG] ", m_prefix, " ", msg); }
   void Info(string msg)  { if(m_minLevel <= LOG_INFO)  Print("[INFO] ", m_prefix, " ", msg); }
   void Warn(string msg)  { if(m_minLevel <= LOG_WARN)  Print("[WARN] ", m_prefix, " ", msg); }
   void Error(string msg) { if(m_minLevel <= LOG_ERROR) Print("[ERROR] ", m_prefix, " ", msg); }
};

#endif // MACRO_LOGGER_MQH
