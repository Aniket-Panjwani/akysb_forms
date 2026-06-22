/**
 * Box Premier League - Centralized API Layer
 *
 * Provides functions for all frontend-to-backend API communication:
 * - getUploadUrl(fileMetadata) — POST /upload-url
 * - submitRegistration(formData) — POST /register
 * - pollPaymentStatus(sessionId) — GET /payment-status/{sessionId}
 *
 * Configuration:
 *   Set window.BPLConfig.apiBaseUrl to the API Gateway endpoint base URL.
 *   Example: window.BPLConfig = { apiBaseUrl: 'https://abc123.execute-api.ap-south-1.amazonaws.com/prod' };
 *
 * Error handling:
 *   All functions throw an Error with a descriptive message on failure.
 *   Network failures, timeouts, and HTTP error responses are handled uniformly.
 *
 * Requirements: 9.1, 9.2, 9.3, 12.4
 */

(function () {
  'use strict';

  // ─── Configuration ──────────────────────────────────────────────────────────

  /**
   * Get the configured API base URL from window.BPLConfig.
   * Falls back to empty string (relative URLs) if not configured.
   * @returns {string}
   */
  function getApiBaseUrl() {
    return (window.BPLConfig && window.BPLConfig.apiBaseUrl) || '';
  }

  /**
   * Default request timeout in milliseconds (30 seconds).
   * Can be overridden via window.BPLConfig.apiTimeout.
   */
  function getApiTimeout() {
    return (window.BPLConfig && window.BPLConfig.apiTimeout) || 30000;
  }

  // ─── Error Classes ──────────────────────────────────────────────────────────

  /**
   * Custom error for API-related failures.
   * @param {string} message - Human-readable error message
   * @param {number|null} statusCode - HTTP status code (null for network errors)
   * @param {object|null} responseData - Parsed response body from the server
   */
  function ApiError(message, statusCode, responseData) {
    this.name = 'ApiError';
    this.message = message;
    this.statusCode = statusCode || null;
    this.responseData = responseData || null;
    this.stack = (new Error()).stack;
  }
  ApiError.prototype = Object.create(Error.prototype);
  ApiError.prototype.constructor = ApiError;

  // ─── Fetch Wrapper with Timeout and CORS ────────────────────────────────────

  /**
   * Execute a fetch request with timeout, CORS mode, and error handling.
   * @param {string} url - Full URL to request
   * @param {object} options - Fetch options (method, headers, body)
   * @returns {Promise<object>} - Parsed JSON response
   * @throws {ApiError} on network failure, timeout, or HTTP error
   */
  function apiFetch(url, options) {
    var timeout = getApiTimeout();

    // Build fetch options with CORS mode
    var fetchOptions = Object.assign({}, options, {
      mode: 'cors',
      credentials: 'omit',
    });

    // Ensure headers include Content-Type for JSON requests
    if (!fetchOptions.headers) {
      fetchOptions.headers = {};
    }

    // Create an AbortController for timeout handling
    var controller = null;
    var timeoutId = null;

    if (typeof AbortController !== 'undefined') {
      controller = new AbortController();
      fetchOptions.signal = controller.signal;

      timeoutId = setTimeout(function () {
        controller.abort();
      }, timeout);
    }

    return fetch(url, fetchOptions)
      .then(function (response) {
        // Clear timeout on response received
        if (timeoutId) {
          clearTimeout(timeoutId);
        }

        // Parse the response body as JSON
        return response.json()
          .then(function (data) {
            if (!response.ok) {
              // Extract error message from response
              var errorMsg = data.error || data.message || 'Request failed';
              if (data.fields) {
                // Per-field validation errors from backend
                var fieldErrors = Object.values(data.fields).join('; ');
                errorMsg += ': ' + fieldErrors;
              }
              throw new ApiError(errorMsg, response.status, data);
            }
            return data;
          })
          .catch(function (parseError) {
            // If JSON parsing failed but the response was not ok
            if (parseError instanceof ApiError) {
              throw parseError;
            }
            if (!response.ok) {
              throw new ApiError(
                'Server returned status ' + response.status,
                response.status,
                null
              );
            }
            // JSON parse error on a successful response
            throw new ApiError('Invalid response format from server', response.status, null);
          });
      })
      .catch(function (error) {
        // Clear timeout on error
        if (timeoutId) {
          clearTimeout(timeoutId);
        }

        // Re-throw ApiError as-is
        if (error instanceof ApiError) {
          throw error;
        }

        // Handle abort (timeout)
        if (error.name === 'AbortError') {
          throw new ApiError(
            'Request timed out. Please check your connection and try again.',
            null,
            null
          );
        }

        // Handle network errors (offline, DNS failure, CORS block, etc.)
        throw new ApiError(
          'Network error. Please check your internet connection and try again.',
          null,
          null
        );
      });
  }

  // ─── API Functions ──────────────────────────────────────────────────────────

  /**
   * Request a pre-signed S3 upload URL from the backend.
   *
   * @param {object} fileMetadata - File metadata for the upload
   * @param {string} fileMetadata.fileType - Upload field identifier (e.g., 'dobProof', 'recentPhoto', 'addressProof')
   * @param {string} fileMetadata.fileName - Original file name
   * @param {string} fileMetadata.contentType - MIME type of the file
   * @param {number} fileMetadata.fileSize - File size in bytes
   * @returns {Promise<{uploadUrl: string, fileKey: string}>}
   * @throws {ApiError} on failure
   */
  function getUploadUrl(fileMetadata) {
    var url = getApiBaseUrl() + '/upload-url';

    return apiFetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        fileType: fileMetadata.fileType,
        fileName: fileMetadata.fileName,
        contentType: fileMetadata.contentType,
        fileSize: fileMetadata.fileSize,
      }),
    });
  }

  /**
   * Submit the registration form data and initiate the UPI payment session.
   *
   * @param {object} payload - Registration payload
   * @param {object} payload.formData - All form field values
   * @param {object} payload.uploadKeys - S3 file keys for uploaded documents
   * @returns {Promise<{sessionId: string, upiDeepLink: string, qrCodeData: string, transactionRef: string}>}
   * @throws {ApiError} on failure
   */
  function submitRegistration(payload) {
    var url = getApiBaseUrl() + '/register';

    return apiFetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  }

  /**
   * Poll the payment status for a given session.
   *
   * @param {string} sessionId - The payment session ID to check
   * @returns {Promise<{status: string, registrationId?: string}>}
   *   status: 'pending' | 'success' | 'failed' | 'expired'
   * @throws {ApiError} on failure
   */
  function pollPaymentStatus(sessionId) {
    var url = getApiBaseUrl() + '/payment-status/' + encodeURIComponent(sessionId);

    return apiFetch(url, {
      method: 'GET',
      headers: { 'Accept': 'application/json' },
    });
  }

  // ─── Public API ─────────────────────────────────────────────────────────────

  window.BPLApi = {
    getUploadUrl: getUploadUrl,
    submitRegistration: submitRegistration,
    pollPaymentStatus: pollPaymentStatus,
    ApiError: ApiError,
  };
})();
