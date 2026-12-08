import React from 'react';
import { ShieldCheck, ShieldAlert, ShieldX, Cpu } from 'lucide-react';

export default function VerificationBadge({
  status,
  attempts = 1,
  showAttempts = true,
  mode = 'live',
}) {
  const normStatus = (status || 'UNKNOWN').toUpperCase();
  const isMock = mode === 'mock';

  // Emergency responses bypass ordinary verification.
  if (normStatus === 'NOT_APPLICABLE') {
    return (
      <span
        className="verification-badge unknown"
        title="Ordinary answer verification was not applicable to this emergency response."
      >
        <ShieldAlert size={14} />
        <span>Not Applicable</span>
      </span>
    );
  }

  // Mock mode must never imply real evidence verification.
  if (isMock) {
    if (normStatus === 'PASS') {
      return (
        <span
          className="verification-badge mock"
          title="Development simulation: verification was simulated, not performed on real evidence."
        >
          <Cpu size={14} />
          <span>Development Simulation</span>
          {showAttempts && (
            <span className="verification-attempts-tag">
              Verification simulated
            </span>
          )}
        </span>
      );
    }

    if (normStatus === 'FAIL') {
      return (
        <span
          className="verification-badge fail"
          title="Verification failed in development simulation."
        >
          <ShieldX size={14} />
          <span>Verification Failed</span>
          {showAttempts && (
            <span className="verification-attempts-tag">
              Simulated
            </span>
          )}
        </span>
      );
    }

    return (
      <span
        className="verification-badge unknown"
        title="Unable to determine verification status in development simulation."
      >
        <ShieldAlert size={14} />
        <span>Unable to Verify</span>
        {showAttempts && (
          <span className="verification-attempts-tag">
            Simulated
          </span>
        )}
      </span>
    );
  }

  // Live mode: automated evidence checks, not clinical validation.
  if (normStatus === 'PASS') {
    return (
      <span
        className="verification-badge pass"
        title="Automated evidence checks passed. This does not establish clinical accuracy."
      >
        <ShieldCheck size={14} />
        <span>Evidence Checks Passed</span>
        {showAttempts && (
          <span className="verification-attempts-tag">
            {attempts} {attempts === 1 ? 'attempt' : 'attempts'}
          </span>
        )}
      </span>
    );
  }

  if (normStatus === 'FAIL') {
    return (
      <span
        className="verification-badge fail"
        title="Automated verification failed or found insufficient evidence."
      >
        <ShieldX size={14} />
        <span>Verification Failed</span>
        {showAttempts && (
          <span className="verification-attempts-tag">
            {attempts} {attempts === 1 ? 'attempt' : 'attempts'}
          </span>
        )}
      </span>
    );
  }

  return (
    <span
      className="verification-badge unknown"
      title="Unable to conclusively verify with the available evidence."
    >
      <ShieldAlert size={14} />
      <span>Unable to Verify</span>
      {showAttempts && (
        <span className="verification-attempts-tag">
          {attempts} {attempts === 1 ? 'attempt' : 'attempts'}
        </span>
      )}
    </span>
  );
}
