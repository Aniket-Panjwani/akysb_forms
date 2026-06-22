/**
 * Box Premier League - Document Upload Component
 *
 * Handles file uploads for DOB proof, recent photo, and address proof fields.
 * Supports file selection via input, clipboard paste, and camera capture.
 * Validates files client-side, obtains pre-signed S3 URLs, uploads directly
 * to S3, and displays preview thumbnails.
 */

(function () {
  'use strict';

  // ─── Constants ────────────────────────────────────────────────────────────────

  var UPLOAD_FIELDS = ['dobProof', 'recentPhoto', 'addressProof'];
  var IMAGE_TYPES = ['image/png', 'image/jpeg'];
  var PDF_TYPE = 'application/pdf';

  // ─── Upload State ─────────────────────────────────────────────────────────────

  /**
   * Upload state per field. Tracks file keys returned from S3 after upload.
   * {
   *   dobProof: { fileKey: 'temp/uuid/file.png', status: 'uploaded' | 'uploading' | 'error' | 'idle', file: File },
   *   recentPhoto: { ... },
   *   addressProof: { ... }
   * }
   */
  var uploadState = {
    dobProof: { fileKey: null, status: 'idle', file: null },
    recentPhoto: { fileKey: null, status: 'idle', file: null },
    addressProof: { fileKey: null, status: 'idle', file: null },
  };

  // ─── Utility Functions ────────────────────────────────────────────────────────

  /**
   * Show an error toast message near a specific upload field.
   * @param {string} fieldId - The upload field ID
   * @param {string} message - Error message to display
   */
  function showUploadError(fieldId, message) {
    var errorDiv = document.getElementById(fieldId + '-error');
    if (errorDiv) {
      errorDiv.textContent = message;
    }
    var field = document.getElementById(fieldId);
    if (field) {
      field.classList.add('error');
    }
  }

  /**
   * Clear error for an upload field.
   * @param {string} fieldId
   */
  function clearUploadError(fieldId) {
    var errorDiv = document.getElementById(fieldId + '-error');
    if (errorDiv) {
      errorDiv.textContent = '';
    }
    var field = document.getElementById(fieldId);
    if (field) {
      field.classList.remove('error');
    }
  }

  /**
   * Display a file preview in the preview container for a given field.
   * For images (PNG/JPEG): shows thumbnail.
   * For PDFs: shows a PDF icon with filename.
   * @param {string} fieldId
   * @param {File} file
   */
  function showPreview(fieldId, file) {
    var previewDiv = document.getElementById(fieldId + '-preview');
    if (!previewDiv) return;

    // Clear existing preview
    previewDiv.innerHTML = '';

    if (IMAGE_TYPES.indexOf(file.type) !== -1) {
      // Image preview: read as data URL and display thumbnail
      var reader = new FileReader();
      reader.onload = function (e) {
        var img = document.createElement('img');
        img.src = e.target.result;
        img.alt = 'Preview of ' + file.name;
        img.className = 'upload-thumbnail';
        img.style.maxWidth = '200px';
        img.style.maxHeight = '200px';
        img.style.borderRadius = '4px';
        img.style.marginTop = '8px';
        previewDiv.appendChild(img);
      };
      reader.readAsDataURL(file);
    } else if (file.type === PDF_TYPE) {
      // PDF preview: show icon and filename
      var pdfContainer = document.createElement('div');
      pdfContainer.className = 'upload-pdf-preview';
      pdfContainer.style.display = 'flex';
      pdfContainer.style.alignItems = 'center';
      pdfContainer.style.gap = '8px';
      pdfContainer.style.marginTop = '8px';

      var pdfIcon = document.createElement('span');
      pdfIcon.textContent = '📄';
      pdfIcon.style.fontSize = '2rem';
      pdfIcon.setAttribute('aria-hidden', 'true');

      var pdfName = document.createElement('span');
      pdfName.textContent = file.name;
      pdfName.className = 'upload-pdf-name';

      pdfContainer.appendChild(pdfIcon);
      pdfContainer.appendChild(pdfName);
      previewDiv.appendChild(pdfContainer);
    }
  }

  /**
   * Clear the preview for a given field.
   * @param {string} fieldId
   */
  function clearPreview(fieldId) {
    var previewDiv = document.getElementById(fieldId + '-preview');
    if (previewDiv) {
      previewDiv.innerHTML = '';
    }
  }

  /**
   * Show a retry button in the preview area for a given field.
   * @param {string} fieldId
   * @param {File} file - The file to retry uploading
   */
  function showRetryButton(fieldId, file) {
    var previewDiv = document.getElementById(fieldId + '-preview');
    if (!previewDiv) return;

    // Clear existing content
    previewDiv.innerHTML = '';

    var retryBtn = document.createElement('button');
    retryBtn.type = 'button';
    retryBtn.className = 'upload-retry-btn';
    retryBtn.textContent = 'Retry Upload';
    retryBtn.style.marginTop = '8px';
    retryBtn.style.padding = '6px 12px';
    retryBtn.style.cursor = 'pointer';
    retryBtn.setAttribute('aria-label', 'Retry uploading ' + file.name);

    retryBtn.addEventListener('click', function () {
      processFile(fieldId, file);
    });

    previewDiv.appendChild(retryBtn);
  }

  // ─── File Processing ──────────────────────────────────────────────────────────

  /**
   * Process a selected/pasted/captured file for a given upload field.
   * Validates the file, requests a pre-signed URL, uploads to S3, and shows preview.
   * @param {string} fieldId
   * @param {File} file
   */
  function processFile(fieldId, file) {
    if (!file) return;

    // Clear previous errors and preview
    clearUploadError(fieldId);
    clearPreview(fieldId);

    // Client-side validation using BPLValidators.validateFile
    var validation = window.BPLValidators.validateFile(file);
    if (!validation.valid) {
      showUploadError(fieldId, validation.message);
      uploadState[fieldId] = { fileKey: null, status: 'error', file: null };
      return;
    }

    // Update state to uploading
    uploadState[fieldId] = { fileKey: null, status: 'uploading', file: file };

    // Show preview immediately (optimistic)
    showPreview(fieldId, file);

    // Request pre-signed URL from backend
    var fileMetadata = {
      fileType: fieldId,
      fileName: file.name,
      contentType: file.type,
      fileSize: file.size,
    };

    getUploadUrl(fileMetadata)
      .then(function (response) {
        // Upload file directly to S3 using pre-signed PUT URL
        return uploadToS3(response.uploadUrl, file).then(function () {
          return response;
        });
      })
      .then(function (response) {
        // Upload successful — store file key in state
        uploadState[fieldId] = { fileKey: response.fileKey, status: 'uploaded', file: file };
        clearUploadError(fieldId);

        // Update payment button state if BPLValidators is available
        if (window.BPLValidators && window.BPLValidators.updatePaymentButtonState) {
          window.BPLValidators.updatePaymentButtonState();
        }
      })
      .catch(function (error) {
        // Network or upload failure — show retry button
        uploadState[fieldId] = { fileKey: null, status: 'error', file: file };
        showUploadError(fieldId, 'Upload failed. Please try again.');
        showRetryButton(fieldId, file);
      });
  }

  /**
   * Get a pre-signed upload URL from the backend.
   * Uses BPLApi.getUploadUrl if available, otherwise makes a direct fetch call.
   * @param {object} fileMetadata - { fileType, fileName, contentType, fileSize }
   * @returns {Promise<{uploadUrl: string, fileKey: string}>}
   */
  function getUploadUrl(fileMetadata) {
    // Use BPLApi if it has been loaded (from api.js)
    if (window.BPLApi && window.BPLApi.getUploadUrl) {
      return window.BPLApi.getUploadUrl(fileMetadata);
    }

    // Fallback: direct fetch to the API endpoint
    var apiBaseUrl = (window.BPLConfig && window.BPLConfig.apiBaseUrl) || '';
    return fetch(apiBaseUrl + '/upload-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(fileMetadata),
    }).then(function (response) {
      if (!response.ok) {
        return response.json().then(function (data) {
          throw new Error(data.error || 'Failed to get upload URL');
        });
      }
      return response.json();
    });
  }

  /**
   * Upload a file directly to S3 using a pre-signed PUT URL.
   * @param {string} uploadUrl - The pre-signed PUT URL
   * @param {File} file - The file to upload
   * @returns {Promise<void>}
   */
  function uploadToS3(uploadUrl, file) {
    return fetch(uploadUrl, {
      method: 'PUT',
      headers: { 'Content-Type': file.type },
      body: file,
    }).then(function (response) {
      if (!response.ok) {
        throw new Error('S3 upload failed with status: ' + response.status);
      }
    });
  }

  // ─── Event Handlers ───────────────────────────────────────────────────────────

  /**
   * Handle file input change event (file selection).
   * @param {string} fieldId
   * @param {Event} event
   */
  function handleFileInputChange(fieldId, event) {
    var file = event.target.files && event.target.files[0];
    if (file) {
      processFile(fieldId, file);
    }
  }

  /**
   * Handle clipboard paste event for a given field.
   * Supports pasting images (screenshot paste).
   * @param {string} fieldId
   * @param {ClipboardEvent} event
   */
  function handlePaste(fieldId, event) {
    var items = event.clipboardData && event.clipboardData.items;
    if (!items) return;

    for (var i = 0; i < items.length; i++) {
      var item = items[i];
      if (item.kind === 'file') {
        var file = item.getAsFile();
        if (file) {
          event.preventDefault();
          processFile(fieldId, file);
          return;
        }
      }
    }
  }

  /**
   * Handle camera capture. Opens the camera on mobile devices.
   * This is achieved by triggering a file input with capture attribute.
   * @param {string} fieldId
   */
  function handleCameraCapture(fieldId) {
    // Create a temporary file input with capture attribute for camera
    var cameraInput = document.createElement('input');
    cameraInput.type = 'file';
    cameraInput.accept = 'image/png,image/jpeg';
    cameraInput.setAttribute('capture', 'environment');
    cameraInput.style.display = 'none';

    cameraInput.addEventListener('change', function () {
      var file = cameraInput.files && cameraInput.files[0];
      if (file) {
        processFile(fieldId, file);
      }
      // Clean up
      document.body.removeChild(cameraInput);
    });

    document.body.appendChild(cameraInput);
    cameraInput.click();
  }

  // ─── Initialization ───────────────────────────────────────────────────────────

  /**
   * Initialize upload functionality for all upload fields.
   * Binds event listeners for file input change and paste events.
   */
  function initUpload() {
    UPLOAD_FIELDS.forEach(function (fieldId) {
      var fileInput = document.getElementById(fieldId);
      if (!fileInput) return;

      // File input change (file selection or camera capture via accept/capture attributes)
      fileInput.addEventListener('change', function (event) {
        handleFileInputChange(fieldId, event);
      });

      // Clipboard paste: listen on the form-group parent container
      var formGroup = fileInput.closest('.form-group');
      if (formGroup) {
        formGroup.addEventListener('paste', function (event) {
          handlePaste(fieldId, event);
        });
      }
    });

    // Also listen for paste on the entire document (to catch paste when
    // the upload field area is focused/visible)
    document.addEventListener('paste', function (event) {
      // Determine which upload field is currently active/focused
      var activeElement = document.activeElement;
      if (activeElement) {
        var fieldId = activeElement.id;
        if (UPLOAD_FIELDS.indexOf(fieldId) !== -1) {
          handlePaste(fieldId, event);
        }
      }
    });
  }

  // ─── Initialize on DOM Ready ──────────────────────────────────────────────────

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initUpload);
  } else {
    initUpload();
  }

  // ─── Public API ───────────────────────────────────────────────────────────────

  /**
   * Get all file keys for uploaded documents.
   * Used by the payment/registration flow to include file keys in submission.
   * @returns {{ dobProof: string|null, recentPhoto: string|null, addressProof: string|null }}
   */
  function getFileKeys() {
    return {
      dobProof: uploadState.dobProof.fileKey,
      recentPhoto: uploadState.recentPhoto.fileKey,
      addressProof: uploadState.addressProof.fileKey,
    };
  }

  /**
   * Check if all required files have been uploaded successfully.
   * @returns {boolean}
   */
  function allFilesUploaded() {
    return UPLOAD_FIELDS.every(function (fieldId) {
      return uploadState[fieldId].status === 'uploaded' && uploadState[fieldId].fileKey !== null;
    });
  }

  /**
   * Get the upload status for a specific field.
   * @param {string} fieldId
   * @returns {{ fileKey: string|null, status: string, file: File|null }}
   */
  function getFieldStatus(fieldId) {
    return uploadState[fieldId] || { fileKey: null, status: 'idle', file: null };
  }

  /**
   * Reset the upload state for a specific field.
   * @param {string} fieldId
   */
  function resetField(fieldId) {
    uploadState[fieldId] = { fileKey: null, status: 'idle', file: null };
    clearPreview(fieldId);
    clearUploadError(fieldId);
    var fileInput = document.getElementById(fieldId);
    if (fileInput) {
      fileInput.value = '';
    }
  }

  /**
   * Trigger camera capture for a given field.
   * Can be called from external code (e.g., a "Take Photo" button).
   * @param {string} fieldId
   */
  function triggerCamera(fieldId) {
    if (UPLOAD_FIELDS.indexOf(fieldId) !== -1) {
      handleCameraCapture(fieldId);
    }
  }

  // ─── Expose via window.BPLUpload ─────────────────────────────────────────────

  window.BPLUpload = {
    getFileKeys: getFileKeys,
    allFilesUploaded: allFilesUploaded,
    getFieldStatus: getFieldStatus,
    resetField: resetField,
    triggerCamera: triggerCamera,
    processFile: processFile,
  };
})();
