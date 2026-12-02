/* Server.h — giao diện chuẩn Arduino (G4b). */
#pragma once
#include "Arduino.h"

class Server : public Print {
public:
    virtual void begin() = 0;
};
