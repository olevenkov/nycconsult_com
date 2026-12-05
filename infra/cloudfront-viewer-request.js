// CloudFront Function (runtime: cloudfront-js-2.0), event type: Viewer request.
// Attach to the distribution's default behavior.
//
// 1. Redirects www.nycconsult.com to nycconsult.com (301), so each page has one address.
// 2. Redirects folder URLs such as /insights/ to /insights/index.html (301). S3 does not
//    serve index pages for folders, which is why these URLs currently return 403.
function handler(event) {
  var request = event.request;
  var host = (request.headers.host && request.headers.host.value) || "";
  var uri = request.uri;

  if (host.indexOf("www.") === 0) {
    return redirect("https://nycconsult.com" + uri + queryString(request));
  }

  if (uri.charAt(uri.length - 1) === "/") {
    if (uri === "/") return request; // the homepage is served as /index.html by the default root object
    return redirect("https://nycconsult.com" + uri + "index.html" + queryString(request));
  }

  return request;
}

function redirect(location) {
  return {
    statusCode: 301,
    statusDescription: "Moved Permanently",
    headers: { location: { value: location } },
  };
}

function queryString(request) {
  var parts = [];
  for (var key in request.querystring) {
    var item = request.querystring[key];
    parts.push(key + "=" + item.value);
  }
  return parts.length ? "?" + parts.join("&") : "";
}
