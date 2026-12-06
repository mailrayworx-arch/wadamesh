#pragma once

#include <cmath>

// Keep in step with parse_radio_profile() in uconsole_aio.py.
inline bool uconsoleRadioValuesValid(float freq, float bw, int sf, int cr, int tx, float af) {
  if (!(freq >= 150 && freq <= 960 && bw >= 7.8f && bw <= 500 && af >= 0 && af <= 9) ||
      sf < 5 || sf > 12 || cr < 5 || cr > 8 || tx < -9 || tx > 22) return false;
  const long hz = std::lround(bw * 1000.0);
  const int widths[] = {7800, 10400, 15600, 20800, 31250, 41700, 62500, 125000, 250000, 500000};
  bool supported = false;
  for (int width : widths) supported |= hz == width;
  if (!supported) return false;
  const long centerHz = 1000 * std::lround(freq * 1000.0);
  const long bands[][2] = {{433050000, 434790000}, {869400000, 869650000}, {902000000, 928000000}};
  for (const auto& band : bands) {
    if (2 * band[0] + hz <= 2 * centerHz && 2 * centerHz <= 2 * band[1] - hz) return true;
  }
  return false;
}
