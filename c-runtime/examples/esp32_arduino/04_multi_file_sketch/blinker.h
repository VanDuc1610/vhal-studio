#pragma once
#include <Arduino.h>

// Nhấp nháy không chặn (millis), mỗi đối tượng một chân.
class Blinker {
 public:
  Blinker(int pin, unsigned long period_ms);
  void begin();
  void update();

 private:
  int pin_;
  unsigned long period_, last_ = 0;
  bool on_ = false;
};
