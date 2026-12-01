"""Simple-rule signals (spec rung 1), all known at the close of t."""
import numpy as np


def momentum_12_1(P):
    return P.shift(21) / P.shift(252) - 1


def reversal_5(P):
    return -(P / P.shift(5) - 1)
