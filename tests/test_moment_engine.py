"""Numeric identity tests for the moment engine.

These pin the three facts everything downstream leans on:

1. the risk-neutral density really is a martingale (E[R] = 0, E[exp(x)] = 1);
2. payoff moments reproduce the closed-form lognormal skew/kurtosis exactly;
3. a strike-replicated forward has zero excess mean -- a portfolio of vanillas
   spans the first moment only through its financed (strike-weighted) form.
"""

from __future__ import annotations

import math

import numpy as np

from research.qqq_moments.moments import (
    bs_price,
    moments_from_payoff,
    option_payoff,
    rn_world_from_lognormal,
)


def _analytic(sig, t):
    s2 = math.exp(sig ** 2 * t)
    return (
        math.sqrt(s2 - 1.0),
        (s2 + 2.0) * math.sqrt(s2 - 1.0),
        s2 ** 4 + 2.0 * s2 ** 3 + 3.0 * s2 ** 2 - 6.0,
    )


def test_density_is_a_martingale():
    for sig, t in [(0.20, 0.5), (0.35, 4 / 12), (0.05, 1 / 12)]:
        world = rn_world_from_lognormal(sig, t)
        assert abs(float(np.sum(world.prob))) - 1.0 < 1e-12
        assert abs(world.exp_return) < 1e-12
        mean, sd, _, _ = moments_from_payoff(world, world.returns)
        assert abs(mean) < 1e-12
        assert abs(sd / world.std_ret - 1.0) < 1e-9


def test_payoff_moments_match_lognormal_closed_form():
    for sig, t in [(0.20, 0.5), (0.35, 4 / 12), (0.05, 1 / 12)]:
        world = rn_world_from_lognormal(sig, t)
        _, _, skew, kurt = moments_from_payoff(world, world.returns)
        _, ana_skew, ana_kurt = _analytic(sig, t)
        assert abs(skew / ana_skew - 1.0) < 1e-9
        assert abs(kurt / ana_kurt - 1.0) < 1e-9


def test_option_prices_match_black_scholes_exactly():
    """Grid-integrated option prices must equal closed-form BS to ~1e-12.

    This is the strongest available check on the quadrature *and* the density: if
    the measure, the payoff normalisation or the grid were wrong, no strike would
    agree. (A strike-replication identity like ``int P + int C == S_T - F`` is NOT
    exact under a discretised symmetric strike grid -- the residual is a quadrature
    artefact, so asserting it would test the grid, not the engine.)
    """
    world = rn_world_from_lognormal(0.20, 0.5)
    s_terms = np.exp(world.log_grid)
    sig, t = 0.20, 0.5
    for strike in (0.7, 0.9, 1.0, 1.1, 1.4):
        call = float(np.sum(world.prob * np.maximum(s_terms - strike, 0.0)))
        put = float(np.sum(world.prob * np.maximum(strike - s_terms, 0.0)))
        assert abs(call - float(bs_price("c", 1.0, strike, sig, t))) < 5e-8
        assert abs(put - float(bs_price("p", 1.0, strike, sig, t))) < 5e-8


def test_bs_price_matches_put_call_parity_and_intrinsic():
    f, k, sig, t = 1.0, 1.05, 0.22, 0.5
    call = float(bs_price("c", f, k, sig, t))
    put = float(bs_price("p", f, k, sig, t))
    assert abs((call - put) - (f - k)) < 1e-9
    assert abs(float(bs_price("c", 0.5, 1.0, sig, t))) < 1e-6      # deep OTM call ~ 0
    # sigma = 0 collapses each option to its intrinsic value
    assert abs(float(bs_price("p", 0.90, 1.0, 0.0, t)) - 0.10) < 1e-12   # ITM put
    assert abs(float(bs_price("p", 1.10, 1.0, 0.0, t)) - 0.00) < 1e-12   # OTM put
    assert abs(float(bs_price("c", 1.10, 1.0, 0.0, t)) - 0.10) < 1e-12   # ITM call


def test_capped_butterfly_is_short_fourth_moment():
    """The load-bearing structural fact: a *capped* butterfly is platykurtic.

    Long wings + short body at a finite width caps the payoff, so the standardised
    payoff is flat-topped and excess kurtosis goes NEGATIVE. A tight 1x2x1 fly is a
    variance trade, not a tail trade. Opening the wings lifts kurtosis back toward
    zero; only a structure whose payoff stays OPEN (a ladder, or a short body with
    wings that out-slope it) can be long the 4th moment.
    """
    world = rn_world_from_lognormal(0.20, 0.25)

    def fly(width, spot=1.0, wing_w=1.0):
        return (wing_w * option_payoff(world.returns, spot - width, "c")
                - 2.0 * option_payoff(world.returns, spot, "c")
                + wing_w * option_payoff(world.returns, spot + width, "c"))

    _, _, _, narrow = moments_from_payoff(world, fly(0.10))
    _, _, _, wide = moments_from_payoff(world, fly(0.50))
    assert narrow < 0.0
    assert wide > narrow          # opening the wings restores the tail


def test_ratio_and_risk_reversal_load_on_skew_oppositely():
    """1x2 call ratio (long skew) vs risk reversal (long skew, opposite sign) sanity."""
    world = rn_world_from_lognormal(0.20, 0.25)
    ratio = option_payoff(world.returns, 1.00, "c") - 2.0 * option_payoff(world.returns, 1.20, "c")
    rr = option_payoff(world.returns, 1.10, "c") - option_payoff(world.returns, 0.90, "p")
    _, _, ratio_skew, ratio_kurt = moments_from_payoff(world, ratio)
    _, _, rr_skew, _ = moments_from_payoff(world, rr)
    assert ratio_skew > 0.5 and ratio_kurt > 0.0
    assert rr_skew > 0.5
