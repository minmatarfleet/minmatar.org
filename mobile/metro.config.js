const { getDefaultConfig } = require('expo/metro-config');
const path = require('path');

const config = getDefaultConfig(__dirname);

config.resolver.assetExts.push('woff', 'woff2');

const DECODE_SHIM = path.resolve(__dirname, 'src/shims/decode_uri_component.js');

// react-native-svg's package.json "react-native" field points at TypeScript source,
// which breaks Metro resolution for internal imports like ./utils/fetchData.
const defaultResolveRequest = config.resolver.resolveRequest;

config.resolver.resolveRequest = (context, moduleName, platform) => {
  if (moduleName === 'react-native-svg') {
    return {
      filePath: path.resolve(
        __dirname,
        'node_modules/react-native-svg/lib/commonjs/index.js',
      ),
      type: 'sourceFile',
    };
  }

  // See the shim: query-string expects the older CommonJS decode-uri-component.
  if (moduleName === 'decode-uri-component' && context.originModulePath !== DECODE_SHIM) {
    return { filePath: DECODE_SHIM, type: 'sourceFile' };
  }

  if (defaultResolveRequest) {
    return defaultResolveRequest(context, moduleName, platform);
  }

  return context.resolveRequest(context, moduleName, platform);
};

module.exports = config;
