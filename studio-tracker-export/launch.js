chrome.action.onClicked.addListener(tab => {
  const url = new URL(chrome.runtime.getURL("reports.html"));
  if (tab.url?.startsWith("https://ct.orangetheory.com/")) url.searchParams.set("tab", tab.id);
  chrome.tabs.create({url: url.href});
});
