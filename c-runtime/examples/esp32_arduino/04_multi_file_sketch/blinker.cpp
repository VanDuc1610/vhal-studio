#include "blinker.h"

Blinker::Blinker(int pin, unsigned long period_ms) : pin_(pin), period_(period_ms) {}

void Blinker::begin() {
  pinMode(pin_, OUTPUT);
  digitalWrite(pin_, LOW);
  last_ = millis();
}

void Blinker::update() {
  if (millis() - last_ >= period_) {
    last_ += period_;
    on_ = !on_;
    digitalWrite(pin_, on_ ? HIGH : LOW);
  }
}
