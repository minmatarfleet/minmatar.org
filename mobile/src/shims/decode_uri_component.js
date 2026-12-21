// query-string (used by expo-router to read links) loads decode-uri-component with
// require() and calls the result. From 0.5 on, the version with the security fixes, that
// package is an ES module and require() returns { default }. metro.config.js sends
// query-string here instead.
module.exports = require('decode-uri-component').default;
