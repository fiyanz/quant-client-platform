//+------------------------------------------------------------------+
//|                                                       Levels.mqh |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_LEVELS_MQH
#define MACRO_LEVELS_MQH

struct Level {
    double price;
    bool   isHigh;
    bool   valid;
    string tag;
};

class CLevelTracker {
public:
    Level pdHigh, pdLow;
    Level pwHigh, pwLow;
    Level asiaHigh, asiaLow;
    Level lonHigh, lonLow;
    Level nyHigh, nyLow;
    Level psHigh, psLow;

private:
    int m_asiaStart, m_asiaEnd;
    int m_lonStart, m_lonEnd;
    int m_nyStart, m_nyEnd;
    int m_swingLeft, m_swingRight;

    bool HighLowBetween(int shiftFrom, int shiftTo, double &outHigh, double &outLow) {
        if(shiftFrom < shiftTo) { int t = shiftFrom; shiftFrom = shiftTo; shiftTo = t; }
        outHigh = -1.0;
        outLow  = 9999999.0;
        for(int i = shiftTo; i <= shiftFrom; i++) {
            double h = iHigh(Symbol(), PERIOD_H1, i);
            double l = iLow(Symbol(), PERIOD_H1, i);
            if(h <= 0 || l <= 0) continue;
            if(h > outHigh) outHigh = h;
            if(l < outLow)  outLow  = l;
        }
        return (outHigh > 0 && outLow < 9999999.0);
    }

    void UpdateOneSession(int startH, int endH, Level &outHigh, Level &outLow, string tag) {
        datetime now = TimeCurrent();
        datetime todayStart = now - (now % 86400);
        datetime sessStart = todayStart + (startH * 3600);
        datetime sessEnd   = todayStart + (endH * 3600);

        if(now < sessEnd) {
            sessStart -= 86400;
            sessEnd   -= 86400;
        }

        int shiftStart = iBarShift(Symbol(), PERIOD_H1, sessStart, true);
        int shiftEnd   = iBarShift(Symbol(), PERIOD_H1, sessEnd,   true);

        if(shiftStart < 0 || shiftEnd < 0) return;

        double hi, lo;
        if(HighLowBetween(shiftStart, shiftEnd, hi, lo)) {
            outHigh.price = hi; outHigh.isHigh = true;  outHigh.valid = true; outHigh.tag = tag + "H";
            outLow.price  = lo; outLow.isHigh  = false; outLow.valid  = true; outLow.tag  = tag + "L";
        }
    }

public:
    CLevelTracker(int aStart=2, int aEnd=8, int lStart=9, int lEnd=17, int nStart=14, int nEnd=22, int sLeft=30, int sRight=3) {
        m_asiaStart = aStart; m_asiaEnd = aEnd;
        m_lonStart = lStart; m_lonEnd = lEnd;
        m_nyStart = nStart; m_nyEnd = nEnd;
        m_swingLeft = sLeft; m_swingRight = sRight;
    }

    void UpdatePrevDay() {
        datetime now = TimeCurrent();
        datetime todayStart = now - (now % 86400); 
        datetime yestStart  = todayStart - 86400;

        int shiftTodayStart = iBarShift(Symbol(), PERIOD_H1, todayStart, true);
        int shiftYestStart  = iBarShift(Symbol(), PERIOD_H1, yestStart,  true);

        if(shiftTodayStart < 0 || shiftYestStart < 0) return;

        int shiftYestEnd = shiftTodayStart + 1;
        double hi, lo;
        if(HighLowBetween(shiftYestStart, shiftYestEnd, hi, lo)) {
            pdHigh.price = hi; pdHigh.isHigh = true;  pdHigh.valid = true; pdHigh.tag = "PDH";
            pdLow.price  = lo; pdLow.isHigh  = false; pdLow.valid  = true; pdLow.tag  = "PDL";
        }
    }

    void UpdatePrevWeek() {
        datetime now = TimeCurrent();
        int dayOfWeek = TimeDayOfWeek(now);
        int daysFromMonday = (dayOfWeek == 0) ? 6 : (dayOfWeek - 1);

        datetime todayStart = now - (now % 86400);
        datetime thisWeekStart = todayStart - (daysFromMonday * 86400);
        datetime lastWeekStart = thisWeekStart - (7 * 86400);

        int shiftThisWeek = iBarShift(Symbol(), PERIOD_H1, thisWeekStart, true);
        int shiftLastWeek = iBarShift(Symbol(), PERIOD_H1, lastWeekStart, true);

        if(shiftThisWeek < 0 || shiftLastWeek < 0) return;

        int shiftLastWeekEnd = shiftThisWeek + 1;
        double hi, lo;
        if(HighLowBetween(shiftLastWeek, shiftLastWeekEnd, hi, lo)) {
            pwHigh.price = hi; pwHigh.isHigh = true;  pwHigh.valid = true; pwHigh.tag = "PWH";
            pwLow.price  = lo; pwLow.isHigh  = false; pwLow.valid  = true; pwLow.tag  = "PWL";
        }
    }

    void UpdateSessions() {
        UpdateOneSession(m_asiaStart, m_asiaEnd, asiaHigh, asiaLow, "ASIA");
        UpdateOneSession(m_lonStart, m_lonEnd, lonHigh, lonLow, "LON");
        UpdateOneSession(m_nyStart, m_nyEnd, nyHigh, nyLow, "NY");
    }

    void UpdateSwings() {
        int needed = m_swingLeft + m_swingRight + 1;
        int total = iBars(Symbol(), PERIOD_H1);
        if(total < needed + 5) return;

        int pivotIdx = m_swingRight;
        double pivotHi = iHigh(Symbol(), PERIOD_H1, pivotIdx);
        double pivotLo = iLow(Symbol(), PERIOD_H1, pivotIdx);

        bool isSwingHigh = true;
        for(int i = 0; i < needed; i++) {
            if(i == pivotIdx) continue;
            if(iHigh(Symbol(), PERIOD_H1, i) >= pivotHi) { isSwingHigh = false; break; }
        }
        if(isSwingHigh) {
            psHigh.price  = pivotHi; psHigh.isHigh = true; psHigh.valid  = true; psHigh.tag = "PSH";
        }

        bool isSwingLow = true;
        for(int i = 0; i < needed; i++) {
            if(i == pivotIdx) continue;
            if(iLow(Symbol(), PERIOD_H1, i) <= pivotLo) { isSwingLow = false; break; }
        }
        if(isSwingLow) {
            psLow.price  = pivotLo; psLow.isHigh = false; psLow.valid  = true; psLow.tag = "PSL";
        }
    }

    void GetAllLevels(Level &arr[]) {
        ArrayResize(arr, 12);
        arr[0] = pdHigh; arr[1] = pdLow;
        arr[2] = pwHigh; arr[3] = pwLow;
        arr[4] = asiaHigh; arr[5] = asiaLow;
        arr[6] = lonHigh; arr[7] = lonLow;
        arr[8] = nyHigh; arr[9] = nyLow;
        arr[10] = psHigh; arr[11] = psLow;
    }

    double FindLiquidityTarget(double entryPrice, bool isBuy, double minRewardPoints, double fallbackPoints) {
        Level lvls[];
        GetAllLevels(lvls);
        double target = 0;
        double bestDist = 999999;

        for(int i=0; i<ArraySize(lvls); i++) {
            if(!lvls[i].valid) continue;
            
            if(isBuy && lvls[i].isHigh && lvls[i].price > entryPrice) {
                double dist = lvls[i].price - entryPrice;
                if(dist >= minRewardPoints * Point() && dist < bestDist) {
                    bestDist = dist;
                    target = lvls[i].price;
                }
            } else if(!isBuy && !lvls[i].isHigh && lvls[i].price < entryPrice) {
                double dist = entryPrice - lvls[i].price;
                if(dist >= minRewardPoints * Point() && dist < bestDist) {
                    bestDist = dist;
                    target = lvls[i].price;
                }
            }
        }
        
        if(target == 0) {
            if(isBuy) target = entryPrice + (fallbackPoints * Point());
            else target = entryPrice - (fallbackPoints * Point());
        }
        return target;
    }
};

#endif
