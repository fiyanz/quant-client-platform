//+------------------------------------------------------------------+
//|                                                      Signals.mqh |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_SIGNALS_MQH
#define MACRO_SIGNALS_MQH

class CWaveTrend {
private:
    int m_channelLen;
    int m_avgLen;
    int m_sigLen;

    double EMA_Step(double price, double prevEMA, int length) {
        double alpha = 2.0 / (length + 1.0);
        return alpha * price + (1.0 - alpha) * prevEMA;
    }

public:
    CWaveTrend(int channelLen = 9, int avgLen = 12, int sigLen = 3) {
        m_channelLen = channelLen;
        m_avgLen = avgLen;
        m_sigLen = sigLen;
    }

    void Compute(double &wt1_cur, double &wt2_cur, double &wt1_prev, double &wt2_prev) {
        wt1_cur = 0; wt2_cur = 0; wt1_prev = 0; wt2_prev = 0;
        int lookback = (m_channelLen + m_avgLen) * 3 + 10;
        int total = iBars(Symbol(), PERIOD_H1);
        if(total < lookback) return;

        double hlc3[]; ArrayResize(hlc3, lookback);
        for(int i = 0; i < lookback; i++) {
            double h = iHigh(Symbol(), PERIOD_H1, i);
            double l = iLow(Symbol(), PERIOD_H1, i);
            double c = iClose(Symbol(), PERIOD_H1, i);
            hlc3[i] = (h + l + c) / 3.0;
        }

        double esa[]; ArrayResize(esa, lookback);
        esa[lookback - 1] = hlc3[lookback - 1];
        for(int i = lookback - 2; i >= 0; i--)
            esa[i] = EMA_Step(hlc3[i], esa[i + 1], m_channelLen);

        double diff[]; ArrayResize(diff, lookback);
        for(int i = 0; i < lookback; i++)
            diff[i] = MathAbs(hlc3[i] - esa[i]);

        double d[]; ArrayResize(d, lookback);
        d[lookback - 1] = diff[lookback - 1];
        for(int i = lookback - 2; i >= 0; i--)
            d[i] = EMA_Step(diff[i], d[i + 1], m_channelLen);

        double ci[]; ArrayResize(ci, lookback);
        for(int i = 0; i < lookback; i++) {
            double denom = 0.015 * d[i];
            ci[i] = (denom == 0) ? 0 : (hlc3[i] - esa[i]) / denom;
        }

        double wt1[]; ArrayResize(wt1, lookback);
        wt1[lookback - 1] = ci[lookback - 1];
        for(int i = lookback - 2; i >= 0; i--)
            wt1[i] = EMA_Step(ci[i], wt1[i + 1], m_avgLen);

        double wt2[]; ArrayResize(wt2, lookback);
        for(int i = 0; i <= 2; i++) {
            double sum = 0;
            for(int k = 0; k < m_sigLen; k++) sum += wt1[i + k];
            wt2[i] = sum / m_sigLen;
        }

        wt1_cur  = wt1[1];
        wt2_cur  = wt2[1];
        wt1_prev = wt1[2];
        wt2_prev = wt2[2];
    }
};

class CMoneyFlow {
private:
    int m_smooth1;
    int m_smooth2;
    double m_closeWeight;

public:
    CMoneyFlow(int smooth1 = 21, int smooth2 = 9, double closeWeight = 0.5) {
        m_smooth1 = smooth1;
        m_smooth2 = smooth2;
        m_closeWeight = closeWeight;
    }

    double Compute() {
        int lookback = m_smooth1 + m_smooth2 + 10;
        int total = iBars(Symbol(), PERIOD_H1);
        if(total < lookback) return 0.0;

        double raw[]; ArrayResize(raw, lookback);
        for(int i = 0; i < lookback; i++) {
            double h = iHigh(Symbol(), PERIOD_H1, i);
            double l = iLow(Symbol(), PERIOD_H1, i);
            double c = iClose(Symbol(), PERIOD_H1, i);
            double o = iOpen(Symbol(), PERIOD_H1, i);
            double range = h - l;
            if(range <= 0) { raw[i] = 0; continue; }
            raw[i] = ((c - o) / range) * 100.0 * m_closeWeight;
        }

        double s1[]; ArrayResize(s1, lookback);
        double sum = 0;
        for(int i = lookback - 1; i >= lookback - m_smooth1; i--) sum += raw[i];
        s1[lookback - m_smooth1] = sum / m_smooth1;

        for(int i = lookback - m_smooth1 - 1; i >= 0; i--) {
            sum = 0;
            for(int k = 0; k < m_smooth1; k++) sum += raw[i + k];
            s1[i] = sum / m_smooth1;
        }

        double finalVal = 0;
        for(int k = 0; k < m_smooth2; k++) finalVal += s1[1 + k];
        return finalVal / m_smooth2;
    }
};

#endif
