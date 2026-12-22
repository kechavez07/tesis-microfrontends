<?php

namespace App\Auth;

use RuntimeException;

/** The message is a fixed reason code for the audit log; it never carries token data (R11). */
final class InvalidToken extends RuntimeException {}
