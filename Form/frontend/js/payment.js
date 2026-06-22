/**
 * Box Premier League - UPI Payment Flow
 *
 * Handles the full payment lifecycle:
 * - Collect form data and file keys on "Proceed to Pay" click
 * - Call POST /register to initiate payment session
 * - Detect mobile vs desktop and trigger UPI deep link or QR code
 * - Poll GET /payment-status/{sessionId} every 5s for up to 5 minutes
 * - Handle success (redirect to confirmation), failure (retry), and timeout
 *
 * Requirements: 9.1, 9.2, 9.3, 9.7, 9.8, 9.9
 */

(function () {
  'use strict';

  // ─── Configuration ──────────────────────────────────────────────────────────

  var API_BASE_URL = (window.BPLConfig && window.BPLConfig.apiBaseUrl) || '';
  var POLL_INTERVAL_MS = 5000; // 5 seconds
  var MAX_POLL_DURATION_MS = 5 * 60 * 1000; // 5 minutes
  var SESSION_TIMEOUT_MS = 30 * 60 * 1000; // 30 minutes
  var REGISTRATION_FEE = 1500;

  // ─── State ──────────────────────────────────────────────────────────────────

  var paymentState = {
    sessionId: null,
    transactionRef: null,
    upiDeepLink: null,
    qrCodeData: null,
    pollTimerId: null,
    pollStartTime: null,
    sessionStartTime: null,
    isProcessing: false,
  };

  // ─── Utility: Mobile Detection ──────────────────────────────────────────────

  /**
   * Detect if the user is on a mobile device using user agent and screen width.
   * @returns {boolean}
   */
  function isMobileDevice() {
    var userAgent = navigator.userAgent || navigator.vendor || '';
    var mobileRegex = /android|webos|iphone|ipad|ipod|blackberry|iemobile|opera mini|mobile/i;
    if (mobileRegex.test(userAgent)) {
      return true;
    }
    // Fallback: screen width heuristic
    if (window.innerWidth <= 768) {
      return true;
    }
    return false;
  }

  // ─── Form Data Collection ───────────────────────────────────────────────────

  /**
   * Collect all form field values into the format expected by POST /register.
   * @returns {{ formData: object, uploadKeys: object }}
   */
  function collectFormData() {
    var form = document.getElementById('registration-form');
    if (!form) return null;

    var formData = {
      center: (document.getElementById('center').value || '').trim(),
      fullName: (document.getElementById('fullName').value || '').trim(),
      dateOfBirth: (document.getElementById('dateOfBirth').value || '').trim(),
      age: parseInt(document.getElementById('age').value, 10) || 0,
      contactNumber: (document.getElementById('contactNumber').value || '').trim(),
      countryCode: document.getElementById('countryCode').value || '+91',
      email: (document.getElementById('email').value || '').trim(),
      playingRole: getRadioValue('playingRole'),
      battingStyle: getRadioValue('battingStyle'),
      bowlingStyle: getRadioValue('bowlingStyle'),
      previousExperience: (document.getElementById('previousExperience').value || '').trim(),
      tShirtSize: (document.getElementById('tShirtSize').value || '').trim(),
      tShirtNumber: parseInt(document.getElementById('tShirtNumber').value, 10) || 0,
      gradingConsent: document.getElementById('gradingConsent').checked,
      termsConsent: document.getElementById('termsConsent').checked,
    };

    // Get file keys from BPLUpload module
    var uploadKeys = { dobProof: null, recentPhoto: null, addressProof: null };
    if (window.BPLUpload && window.BPLUpload.getFileKeys) {
      uploadKeys = window.BPLUpload.getFileKeys();
    }

    return { formData: formData, uploadKeys: uploadKeys };
  }

  /**
   * Get the selected value from a radio group.
   * @param {string} groupName
   * @returns {string}
   */
  function getRadioValue(groupName) {
    var selected = document.querySelector('input[name="' + groupName + '"]:checked');
    return selected ? selected.value : '';
  }

  // ─── UI Helpers ─────────────────────────────────────────────────────────────

  /**
   * Show the payment status area with a message.
   * @param {string} html - HTML content to display
   * @param {string} [className] - Optional CSS class
   */
  function showPaymentStatus(html, className) {
    var statusDiv = document.getElementById('payment-status');
    if (statusDiv) {
      statusDiv.innerHTML = html;
      statusDiv.className = 'payment-status' + (className ? ' ' + className : '');
      statusDiv.hidden = false;
    }
  }

  /**
   * Clear the payment status area.
   */
  function clearPaymentStatus() {
    var statusDiv = document.getElementById('payment-status');
    if (statusDiv) {
      statusDiv.innerHTML = '';
      statusDiv.className = 'payment-status';
      statusDiv.hidden = true;
    }
  }

  /**
   * Show the QR code container with the UPI URI encoded as a QR code.
   * @param {string} upiUri - The UPI deep link URI to encode
   */
  function showQRCode(upiUri) {
    var container = document.getElementById('qr-code-container');
    if (!container) return;

    container.innerHTML = '';
    container.hidden = false;

    // Create a heading for the QR code section
    var heading = document.createElement('p');
    heading.className = 'qr-instruction';
    heading.textContent = 'Scan this QR code with your UPI app to pay:';
    container.appendChild(heading);

    // Create a div for the QR code
    var qrDiv = document.createElement('div');
    qrDiv.id = 'qr-code-image';
    qrDiv.setAttribute('aria-label', 'UPI Payment QR Code');
    container.appendChild(qrDiv);

    // Generate QR code using the QRCode library (loaded via CDN in index.html)
    if (typeof QRCode !== 'undefined') {
      new QRCode(qrDiv, {
        text: upiUri,
        width: 256,
        height: 256,
        colorDark: '#000000',
        colorLight: '#ffffff',
        correctLevel: QRCode.CorrectLevel.M,
      });
    } else {
      // Fallback if QRCode library is not loaded
      qrDiv.textContent = 'QR code library unavailable. Please use this link: ' + upiUri;
    }
  }

  /**
   * Hide the QR code container.
   */
  function hideQRCode() {
    var container = document.getElementById('qr-code-container');
    if (container) {
      container.innerHTML = '';
      container.hidden = true;
    }
  }

  /**
   * Show the waiting/spinner state.
   */
  function showWaitingState() {
    var html =
      '<div class="payment-waiting">' +
      '<div class="payment-spinner" aria-hidden="true"></div>' +
      '<p>Waiting for payment confirmation...</p>' +
      '<p class="payment-subtext">Please complete the payment in your UPI app.</p>' +
      '<button type="button" id="cancelPayment" class="btn-cancel">Cancel Payment</button>' +
      '</div>';
    showPaymentStatus(html, 'waiting');

    // Bind cancel button
    var cancelBtn = document.getElementById('cancelPayment');
    if (cancelBtn) {
      cancelBtn.addEventListener('click', handleCancelPayment);
    }
  }

  /**
   * Show an error message with retry option.
   * @param {string} message - Error message to display
   */
  function showPaymentError(message) {
    var html =
      '<div class="payment-error">' +
      '<p class="error-text">' + escapeHtml(message) + '</p>' +
      '<button type="button" id="retryPayment" class="btn-retry">Retry Payment</button>' +
      '<button type="button" id="cancelPaymentError" class="btn-cancel">Cancel</button>' +
      '</div>';
    showPaymentStatus(html, 'error');

    // Bind buttons
    var retryBtn = document.getElementById('retryPayment');
    if (retryBtn) {
      retryBtn.addEventListener('click', handleRetryPayment);
    }
    var cancelBtn = document.getElementById('cancelPaymentError');
    if (cancelBtn) {
      cancelBtn.addEventListener('click', handleCancelPayment);
    }
  }

  /**
   * Show session expired message.
   */
  function showSessionExpired() {
    var html =
      '<div class="payment-expired">' +
      '<p class="error-text">Payment session has expired. Please try again.</p>' +
      '<button type="button" id="restartPayment" class="btn-retry">Try Again</button>' +
      '</div>';
    showPaymentStatus(html, 'expired');

    var restartBtn = document.getElementById('restartPayment');
    if (restartBtn) {
      restartBtn.addEventListener('click', handleCancelPayment);
    }
  }

  /**
   * Show the confirmation page with registration details.
   * @param {object} data - { registrationId }
   */
  function showConfirmationPage(data) {
    // Hide the form
    var form = document.getElementById('registration-form');
    if (form) {
      form.hidden = true;
    }

    // Populate and show confirmation section
    var confPage = document.getElementById('confirmation-page');
    if (confPage) {
      confPage.hidden = false;
    }

    var confRegId = document.getElementById('conf-registration-id');
    if (confRegId) {
      confRegId.textContent = data.registrationId || 'N/A';
    }

    var confName = document.getElementById('conf-player-name');
    if (confName) {
      var nameEl = document.getElementById('fullName');
      confName.textContent = nameEl ? nameEl.value : '';
    }

    var confCenter = document.getElementById('conf-center');
    if (confCenter) {
      var centerEl = document.getElementById('center');
      confCenter.textContent = centerEl ? centerEl.value : '';
    }

    var confAmount = document.getElementById('conf-amount');
    if (confAmount) {
      confAmount.textContent = '\u20B9' + REGISTRATION_FEE;
    }
  }

  /**
   * Escape HTML special characters to prevent XSS in dynamic content.
   * @param {string} text
   * @returns {string}
   */
  function escapeHtml(text) {
    var div = document.createElement('div');
    div.appendChild(document.createTextNode(text));
    return div.innerHTML;
  }

  /**
   * Set the Proceed to Pay button disabled state and optionally change text.
   * @param {boolean} disabled
   * @param {string} [text]
   */
  function setPayButtonState(disabled, text) {
    var payBtn = document.getElementById('proceedToPay');
    if (payBtn) {
      payBtn.disabled = disabled;
      if (text) {
        payBtn.textContent = text;
      }
    }
  }

  // ─── API Calls ──────────────────────────────────────────────────────────────

  /**
   * Call POST /register to submit form data and initiate payment session.
   * Uses BPLApi.submitRegistration if available (from api.js), otherwise falls back to direct fetch.
   * @param {{ formData: object, uploadKeys: object }} payload
   * @returns {Promise<{ sessionId, upiDeepLink, qrCodeData, transactionRef }>}
   */
  function callRegisterAPI(payload) {
    // Use centralized API module if available
    if (window.BPLApi && window.BPLApi.submitRegistration) {
      return window.BPLApi.submitRegistration(payload);
    }

    // Fallback: direct fetch
    var url = API_BASE_URL + '/register';
    return fetch(url, {
      method: 'POST',
      mode: 'cors',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          var errorMsg = data.error || 'Registration failed';
          if (data.fields) {
            // Per-field errors from backend validation
            var fieldErrors = Object.values(data.fields).join('; ');
            errorMsg += ': ' + fieldErrors;
          }
          throw new Error(errorMsg);
        }
        return data;
      });
    });
  }

  /**
   * Poll GET /payment-status/{sessionId} for payment completion.
   * Uses BPLApi.pollPaymentStatus if available (from api.js), otherwise falls back to direct fetch.
   * @param {string} sessionId
   * @returns {Promise<{ status: string, registrationId?: string }>}
   */
  function pollPaymentStatus(sessionId) {
    // Use centralized API module if available
    if (window.BPLApi && window.BPLApi.pollPaymentStatus) {
      return window.BPLApi.pollPaymentStatus(sessionId);
    }

    // Fallback: direct fetch
    var url = API_BASE_URL + '/payment-status/' + encodeURIComponent(sessionId);
    return fetch(url, {
      method: 'GET',
      mode: 'cors',
      headers: { 'Accept': 'application/json' },
    }).then(function (response) {
      if (!response.ok) {
        throw new Error('Failed to check payment status');
      }
      return response.json();
    });
  }

  // ─── Payment Flow Logic ─────────────────────────────────────────────────────

  /**
   * Start the payment flow: validate form, call register API, trigger UPI.
   */
  function startPaymentFlow() {
    if (paymentState.isProcessing) return;

    // Final validation check
    if (window.BPLValidators && !window.BPLValidators.validateAllFields()) {
      window.BPLValidators.scrollToFirstError();
      return;
    }

    // Collect data
    var payload = collectFormData();
    if (!payload) {
      showPaymentError('Unable to collect form data. Please try again.');
      return;
    }

    // Mark as processing
    paymentState.isProcessing = true;
    setPayButtonState(true, 'Processing...');
    clearPaymentStatus();
    hideQRCode();

    // Call POST /register
    callRegisterAPI(payload)
      .then(function (data) {
        // Store session info
        paymentState.sessionId = data.sessionId;
        paymentState.transactionRef = data.transactionRef;
        paymentState.upiDeepLink = data.upiDeepLink;
        paymentState.qrCodeData = data.qrCodeData;
        paymentState.sessionStartTime = Date.now();

        // Trigger payment based on device type
        triggerPayment();
      })
      .catch(function (error) {
        paymentState.isProcessing = false;
        setPayButtonState(false, 'Proceed to Pay');
        showPaymentError(error.message || 'Failed to initiate payment. Please try again.');
      });
  }

  /**
   * Trigger UPI payment: deep link on mobile, QR code on desktop.
   */
  function triggerPayment() {
    if (isMobileDevice()) {
      triggerMobilePayment();
    } else {
      triggerDesktopPayment();
    }
  }

  /**
   * Mobile: attempt to open UPI deep link. Falls back to QR code if it fails.
   */
  function triggerMobilePayment() {
    var deepLink = paymentState.upiDeepLink;

    // Show waiting state immediately
    showWaitingState();

    // Attempt to open UPI deep link
    var deepLinkOpened = false;

    // Use a visibility change approach: if the page loses visibility
    // shortly after triggering the link, the UPI app likely opened.
    var visibilityTimeout = null;

    function onVisibilityChange() {
      if (document.hidden) {
        deepLinkOpened = true;
        clearTimeout(visibilityTimeout);
        document.removeEventListener('visibilitychange', onVisibilityChange);
      }
    }

    document.addEventListener('visibilitychange', onVisibilityChange);

    // Try opening the UPI deep link
    window.location.href = deepLink;

    // After a short delay, if page is still visible, UPI app was not found
    visibilityTimeout = setTimeout(function () {
      document.removeEventListener('visibilitychange', onVisibilityChange);

      if (!deepLinkOpened) {
        // UPI app not found — fall back to QR code
        showQRCode(paymentState.qrCodeData);
      }
    }, 2000);

    // Start polling regardless
    startPolling();
  }

  /**
   * Desktop: render QR code and start polling.
   */
  function triggerDesktopPayment() {
    showWaitingState();
    showQRCode(paymentState.qrCodeData);
    startPolling();
  }

  // ─── Polling Logic ──────────────────────────────────────────────────────────

  /**
   * Start polling payment status every 5 seconds.
   */
  function startPolling() {
    paymentState.pollStartTime = Date.now();
    poll();
  }

  /**
   * Execute a single poll and schedule the next one if needed.
   */
  function poll() {
    if (!paymentState.sessionId) return;

    // Check if max poll duration exceeded (5 minutes)
    var elapsed = Date.now() - paymentState.pollStartTime;
    if (elapsed >= MAX_POLL_DURATION_MS) {
      handlePollTimeout();
      return;
    }

    // Check if session has expired (30 minutes)
    if (paymentState.sessionStartTime) {
      var sessionElapsed = Date.now() - paymentState.sessionStartTime;
      if (sessionElapsed >= SESSION_TIMEOUT_MS) {
        handleSessionExpired();
        return;
      }
    }

    pollPaymentStatus(paymentState.sessionId)
      .then(function (data) {
        switch (data.status) {
          case 'success':
            handlePaymentSuccess(data);
            break;

          case 'failed':
            handlePaymentFailed();
            break;

          case 'expired':
            handleSessionExpired();
            break;

          case 'pending':
          default:
            // Schedule next poll
            paymentState.pollTimerId = setTimeout(poll, POLL_INTERVAL_MS);
            break;
        }
      })
      .catch(function () {
        // Network error during polling — continue polling (transient failure)
        paymentState.pollTimerId = setTimeout(poll, POLL_INTERVAL_MS);
      });
  }

  /**
   * Stop the polling timer.
   */
  function stopPolling() {
    if (paymentState.pollTimerId) {
      clearTimeout(paymentState.pollTimerId);
      paymentState.pollTimerId = null;
    }
  }

  // ─── Payment Outcome Handlers ───────────────────────────────────────────────

  /**
   * Handle successful payment confirmation.
   * @param {{ registrationId: string }} data
   */
  function handlePaymentSuccess(data) {
    stopPolling();
    paymentState.isProcessing = false;
    hideQRCode();
    clearPaymentStatus();

    // Show confirmation page
    showConfirmationPage({
      registrationId: data.registrationId,
    });
  }

  /**
   * Handle payment failure (declined/failed).
   */
  function handlePaymentFailed() {
    stopPolling();
    paymentState.isProcessing = false;
    hideQRCode();
    setPayButtonState(false, 'Proceed to Pay');
    showPaymentError('Payment was unsuccessful. Please try again.');
  }

  /**
   * Handle poll timeout (5 minutes exceeded without confirmation).
   */
  function handlePollTimeout() {
    stopPolling();
    paymentState.isProcessing = false;
    hideQRCode();
    setPayButtonState(false, 'Proceed to Pay');
    showPaymentError(
      'Payment confirmation timed out. If you completed the payment, please wait a moment and retry. ' +
      'If not, please try again.'
    );
  }

  /**
   * Handle session expired (30 minutes TTL).
   */
  function handleSessionExpired() {
    stopPolling();
    paymentState.isProcessing = false;
    hideQRCode();
    setPayButtonState(false, 'Proceed to Pay');
    showSessionExpired();
  }

  // ─── User Actions ───────────────────────────────────────────────────────────

  /**
   * Handle "Retry Payment" click.
   * Re-initiates the payment flow with the same form data (preserves state).
   */
  function handleRetryPayment() {
    clearPaymentStatus();
    hideQRCode();
    resetPaymentState();
    startPaymentFlow();
  }

  /**
   * Handle "Cancel Payment" click.
   * Stops polling and returns to the form without clearing data.
   */
  function handleCancelPayment() {
    stopPolling();
    resetPaymentState();
    clearPaymentStatus();
    hideQRCode();
    setPayButtonState(false, 'Proceed to Pay');

    // Re-enable the pay button state check
    if (window.BPLValidators && window.BPLValidators.updatePaymentButtonState) {
      window.BPLValidators.updatePaymentButtonState();
    }
  }

  /**
   * Reset payment state for retry or cancel.
   */
  function resetPaymentState() {
    paymentState.sessionId = null;
    paymentState.transactionRef = null;
    paymentState.upiDeepLink = null;
    paymentState.qrCodeData = null;
    paymentState.pollTimerId = null;
    paymentState.pollStartTime = null;
    paymentState.sessionStartTime = null;
    paymentState.isProcessing = false;
  }

  // ─── Initialization ─────────────────────────────────────────────────────────

  /**
   * Initialize the payment module: bind the "Proceed to Pay" button.
   */
  function initPayment() {
    var payBtn = document.getElementById('proceedToPay');
    if (payBtn) {
      payBtn.addEventListener('click', function (e) {
        // Only proceed if the button is not disabled (validators.js also checks)
        if (payBtn.disabled) return;

        // Validators.js already runs validateAllFields on click.
        // If we reach here, the form was considered valid by validators.js.
        startPaymentFlow();
      });
    }
  }

  // ─── Initialize on DOM Ready ──────────────────────────────────────────────────

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initPayment);
  } else {
    initPayment();
  }

  // ─── Public API ─────────────────────────────────────────────────────────────

  window.BPLPayment = {
    startPaymentFlow: startPaymentFlow,
    handleCancelPayment: handleCancelPayment,
    handleRetryPayment: handleRetryPayment,
    isMobileDevice: isMobileDevice,
    getPaymentState: function () {
      return Object.assign({}, paymentState);
    },
  };
})();
