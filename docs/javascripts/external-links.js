// SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// Links that leave the site open in a new tab. Links within the site, including
// in-page anchors, stay in the current tab. Deciding when a link is clicked also
// covers links added after the page loads, such as those in transcripts.
(() => {
  const openExternalLinkInNewTab = (event) => {
    const link = event.target instanceof Element && event.target.closest("a[href]");
    if (!(link instanceof HTMLAnchorElement)) return;
    if (!/^https?:$/.test(link.protocol) || link.origin === window.location.origin) return;
    link.target = "_blank";
    link.relList.add("noopener");
  };

  // Capture the click so the attributes are set before any other handler runs.
  document.addEventListener("click", openExternalLinkInNewTab, true);
})();
