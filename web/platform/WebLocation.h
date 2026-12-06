
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <helpers/SensorManager.h>
#include <helpers/sensors/LocationProvider.h>
#include <stdint.h>

class WebLocationProvider : public LocationProvider {
public:
  long getLatitude() override;
  long getLongitude() override;
  long getAltitude() override;

#if defined(WADA_ZERO) || defined(WADA_GPSD)
  long satellitesCount() override;
#else
  long satellitesCount() override { return 0; }
#endif

  bool isValid() override;
  long getTimestamp() override;

  void sendSentence(const char*) override {}
  void reset() override {}

  void begin() override;
  void stop() override;

#if defined(WADA_GPSD)
  void loop() override;
#else
  void loop() override {}
#endif

  bool isActive() override { return _enabled; }

  void formatDiagnostics(
      char* out,
      size_t out_size
  ) override;

private:
  bool _enabled = false;
};

class WebSensorManager : public SensorManager {
public:
  bool begin() override { return true; }

  int getNumSettings() const override {
    return 1;
  }

  const char* getSettingName(int i) const override {
    return i == 0 ? "gps" : nullptr;
  }

  const char* getSettingValue(int i) const override;

  bool setSettingValue(
      const char* name,
      const char* value
  ) override;

  LocationProvider* getLocationProvider() override {
    return &_gps;
  }

  bool isGPSDetected() const override {
    return true;
  }

private:
  mutable WebLocationProvider _gps;
};

// Host location interface
void wadaHostLocationFix(
    double lat,
    double lon,
    double accuracy_m,
    double alt_m,
    double speed_mps,
    double heading_deg,
    double epoch_s
);

void wadaHostLocationLost(int reason);

bool wadaHostLocation(
    double& lat,
    double& lon
);

bool wadaGpsMotion(
    float* speed_kmh,
    float* course_deg
);
