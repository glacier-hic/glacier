/*******************************************************************************
 * stage_timer.h
 *
 * GLACIER_STAGE_TIMER("label"): time the rest of the scope into X-SCAPE's stage
 * table (StageTimer.h, printed at the end of the process with
 * XSCAPE_STAGE_TIMERS=1), where this X-SCAPE has it; nothing otherwise.
 ******************************************************************************/
#pragma once

#if __has_include("StageTimer.h")
#include "StageTimer.h"
#define GLACIER_STAGE_TIMER(label) \
  const Jetscape::StageTimer glacier_stage_timer_(label)
#else
#define GLACIER_STAGE_TIMER(label)
#endif
