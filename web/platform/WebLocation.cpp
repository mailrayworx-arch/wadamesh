
 // SPDX-License-Identifier: GPL-3.0-or-later
#include "WebLocation.h"
#include <Arduino.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#if defined(__EMSCRIPTEN__)
#include <emscripten.h>
#endif

#if defined(WADA_GPSD)
#include <gps.h>
#include <chrono>
#include <errno.h>
#endif

void LocationProvider::sendSentence(const char*) {}

namespace {

struct HostFix {
  bool valid = false;
  double lat = 0, lon = 0;
  double acc_m = NAN;
  double alt_m = NAN;
  double speed_mps = NAN;
  double heading_deg = NAN;
  double epoch = 0;
};

HostFix s_fix;
bool s_seen = false;

#if defined(WADA_GPSD)

using Clock = std::chrono::steady_clock;

struct gps_data_t s_gps = {};

bool s_connected = false;
int s_satellites = 0;

Clock::time_point s_last_attempt;
Clock::time_point s_last_fix;

void disconnectGpsd() {

  fprintf(stderr,
      "[GPS DEBUG] disconnectGpsd(): connected=%d\n",
      (int)s_connected);
  fflush(stderr);

  if (s_connected) {
    gps_close(&s_gps);
  }

  s_connected = false;
  s_satellites = 0;
  s_fix.valid = false;
}

bool connectGpsd() {

  fprintf(stderr,
      "[GPS DEBUG] connectGpsd(): connecting to 127.0.0.1:2947\n");
  fflush(stderr);

  s_last_attempt = Clock::now();

  memset(&s_gps, 0, sizeof(s_gps));

  int rc = gps_open("127.0.0.1", "2947", &s_gps);

  if (rc != 0) {
    const int err = errno;

    fprintf(stderr,
        "[GPS DEBUG] gps_open FAILED: rc=%d errno=%d (%s)\n",
        rc, err, strerror(err));
    fflush(stderr);

    return false;
  }

  fprintf(stderr,
      "[GPS DEBUG] gps_open successful\n");
  fflush(stderr);

  rc = gps_stream(
        &s_gps,
        WATCH_ENABLE | WATCH_JSON,
        nullptr
      );

  if (rc != 0) {
    const int err = errno;

    fprintf(stderr,
        "[GPS DEBUG] gps_stream FAILED: rc=%d errno=%d (%s)\n",
        rc, err, strerror(err));
    fflush(stderr);

    gps_close(&s_gps);
    return false;
  }

  s_connected = true;
  s_last_fix = Clock::now();

  fprintf(stderr,
      "[GPS DEBUG] GPSD connection established\n");
  fflush(stderr);

  Serial.printf("[gpsd] Connected\n");

  return true;
}

#endif

} // namespace


#if defined(__EMSCRIPTEN__)

EM_JS(void, wada_js_geo_start, (), {
  if (Module["wadaGeoStart"])
    Module["wadaGeoStart"]();
});

EM_JS(void, wada_js_geo_stop, (), {
  if (Module["wadaGeoStop"])
    Module["wadaGeoStop"]();
});

extern "C" {

EMSCRIPTEN_KEEPALIVE
void wadaWebGeoFix(
    double lat,
    double lon,
    double acc,
    double alt,
    double speed,
    double heading,
    double epoch
) {
  wadaHostLocationFix(
      lat, lon, acc, alt,
      speed, heading, epoch
  );
}

EMSCRIPTEN_KEEPALIVE
void wadaWebGeoLost(int reason) {
  wadaHostLocationLost(reason);
}

}

#endif


void wadaHostLocationFix(
    double lat,
    double lon,
    double accuracy_m,
    double alt_m,
    double speed_mps,
    double heading_deg,
    double epoch_s
) {
  if (!(lat >= -90.0 && lat <= 90.0 &&
        lon >= -180.0 && lon <= 180.0))
    return;

  if (lat == 0.0 && lon == 0.0)
    return;

  s_fix.valid = true;
  s_fix.lat = lat;
  s_fix.lon = lon;
  s_fix.acc_m = accuracy_m;
  s_fix.alt_m = alt_m;
  s_fix.speed_mps = speed_mps;
  s_fix.heading_deg = heading_deg;

  s_fix.epoch = epoch_s > 0
      ? epoch_s
      : (double)time(nullptr);

  s_seen = true;
}


void wadaHostLocationLost(int reason) {
  s_fix.valid = false;

  Serial.printf(
      "[web] location: %s\n",
      reason == 1
          ? "not allowed"
          : "unavailable"
  );
}


bool wadaHostLocation(double& lat, double& lon) {
  if (!s_seen)
    return false;

  lat = s_fix.lat;
  lon = s_fix.lon;

  return true;
}


long WebLocationProvider::getLatitude() {
  return s_fix.valid
      ? (long)llround(s_fix.lat * 1.0e6)
      : 0;
}


long WebLocationProvider::getLongitude() {
  return s_fix.valid
      ? (long)llround(s_fix.lon * 1.0e6)
      : 0;
}


long WebLocationProvider::getAltitude() {
  return (s_fix.valid && !isnan(s_fix.alt_m))
      ? (long)llround(s_fix.alt_m * 1000.0)
      : 0;
}


bool WebLocationProvider::isValid() {
  return s_fix.valid;
}


long WebLocationProvider::getTimestamp() {
  return s_fix.valid
      ? (long)s_fix.epoch
      : 0;
}


void WebLocationProvider::begin() {

  fprintf(stderr,
      "[GPS DEBUG] WebLocationProvider::begin(): enabled=%d\n",
      (int)_enabled);
  fflush(stderr);

  if (_enabled) {

    fprintf(stderr,
        "[GPS DEBUG] begin(): already enabled\n");
    fflush(stderr);

    return;
  }

  _enabled = true;

#if defined(__EMSCRIPTEN__)

  wada_js_geo_start();

#elif defined(WADA_GPSD)

  fprintf(stderr,
      "[GPS DEBUG] begin(): WADA_GPSD branch active\n");
  fflush(stderr);

  s_fix.valid = false;
  connectGpsd();

#else

  fprintf(stderr,
      "[GPS DEBUG] begin(): static host location branch\n");
  fflush(stderr);

  if (const char* e = getenv("WADA_GPS")) {
    double la = 0, lo = 0;

    if (sscanf(e, "%lf,%lf", &la, &lo) == 2) {
      wadaHostLocationFix(
          la, lo, 0,
          NAN, NAN, NAN, 0
      );
    }
  }

#endif
}


void WebLocationProvider::stop() {

  fprintf(stderr,
      "[GPS DEBUG] WebLocationProvider::stop(): enabled=%d\n",
      (int)_enabled);
  fflush(stderr);

  if (!_enabled)
    return;

  _enabled = false;

#if defined(__EMSCRIPTEN__)

  wada_js_geo_stop();

#elif defined(WADA_GPSD)

  disconnectGpsd();
  Serial.printf("[gpsd] Disconnected\n");

#endif
}


#if defined(WADA_GPSD)

long WebLocationProvider::satellitesCount() {
  return s_satellites;
}


void WebLocationProvider::loop() {

  if (!_enabled)
    return;

  const auto now = Clock::now();

  // Reconnect every five seconds if necessary
  if (!s_connected) {

    if (now - s_last_attempt >=
        std::chrono::seconds(5)) {
      connectGpsd();
    }

    return;
  }

  // Read only available data.
  // Limit processing per UI cycle.
  for (int i = 0; i < 8; ++i) {

    if (!gps_waiting(&s_gps, 0))
      break;

    s_gps.set = 0;

    if (gps_read(&s_gps, nullptr, 0) < 0) {

      fprintf(stderr,
          "[GPS DEBUG] gps_read FAILED\n");
      fflush(stderr);

      disconnectGpsd();
      Serial.printf("[gpsd] Connection lost\n");
      return;
    }

    if (s_gps.set & SATELLITE_SET) {
      s_satellites = s_gps.satellites_used;
    }

    if ((s_gps.set & MODE_SET) &&
        s_gps.fix.mode < MODE_2D) {

      s_fix.valid = false;
      continue;
    }

    if (!(s_gps.set & LATLON_SET))
      continue;

    if (s_gps.fix.mode < MODE_2D ||
        !isfinite(s_gps.fix.latitude) ||
        !isfinite(s_gps.fix.longitude)) {

      s_fix.valid = false;
      continue;
    }

    double accuracy = NAN;

    if (isfinite(s_gps.fix.epx) &&
        isfinite(s_gps.fix.epy)) {

      accuracy = hypot(
          s_gps.fix.epx,
          s_gps.fix.epy
      );
    }

    double altitude = NAN;

    if (s_gps.fix.mode >= MODE_3D &&
        isfinite(s_gps.fix.altMSL)) {

      altitude = s_gps.fix.altMSL;
    }

    double epoch =
        (double)s_gps.fix.time.tv_sec +
        (double)s_gps.fix.time.tv_nsec / 1.0e9;

    wadaHostLocationFix(
        s_gps.fix.latitude,
        s_gps.fix.longitude,
        accuracy,
        altitude,
        s_gps.fix.speed,
        s_gps.fix.track,
        epoch
    );

    s_last_fix = Clock::now();
  }

  // Do not display an outdated position as valid.
  if (Clock::now() - s_last_fix >
      std::chrono::seconds(5)) {

    s_fix.valid = false;
  }
}

#endif


void WebLocationProvider::formatDiagnostics(
    char* out,
    size_t out_size
) {
  if (!out_size)
    return;

#if defined(WADA_GPSD)

  snprintf(
      out,
      out_size,
      "en:%u fix:%u sats:%d gpsd:%s",
      _enabled ? 1U : 0U,
      s_fix.valid ? 1U : 0U,
      s_satellites,
      s_connected ? "OK" : "OFF"
  );

#else

  if (s_fix.valid && !isnan(s_fix.acc_m)) {

    snprintf(
        out,
        out_size,
        "en:%u fix:1 acc:%.0fm (host location)",
        _enabled ? 1U : 0U,
        s_fix.acc_m
    );

  } else {

    snprintf(
        out,
        out_size,
        "en:%u fix:%u (host location)",
        _enabled ? 1U : 0U,
        s_fix.valid ? 1U : 0U
    );
  }

#endif
}


const char* WebSensorManager::getSettingValue(
    int i
) const {
  return i == 0
      ? (_gps.isActive() ? "1" : "0")
      : nullptr;
}


bool WebSensorManager::setSettingValue(
    const char* name,
    const char* value
) {

  fprintf(stderr,
      "[GPS DEBUG] setSettingValue(): name=%s value=%s\n",
      name ? name : "NULL",
      value ? value : "NULL");
  fflush(stderr);

  if (!name ||
      strcmp(name, "gps") != 0 ||
      !value)
    return false;

  if (strcmp(value, "0") == 0)
    _gps.stop();
  else
    _gps.begin();

  return true;
}


bool wadaGpsMotion(
    float* speed_kmh,
    float* course_deg
) {
  if (!s_fix.valid || isnan(s_fix.speed_mps))
    return false;

  if (speed_kmh)
    *speed_kmh = (float)(s_fix.speed_mps * 3.6);

  if (course_deg)
    *course_deg = isnan(s_fix.heading_deg)
        ? NAN
        : (float)s_fix.heading_deg;

  return true;
}
