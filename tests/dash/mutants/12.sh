#!/usr/bin/env bash
# The banner hides as soon as the page scrolls.
perl -pi -e 's{</body>}{<script>addEventListener("scroll",()=>{document.querySelector("[data-testid=mode-bar]").style.display="none"})</script></body>}' dashboard/templates/page.html
