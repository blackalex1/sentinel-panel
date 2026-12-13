// Xray Core Inbound Compatibility Shim (delegates to Schema-Driven targetField state)
import { compileXraySecuritySettings, populateXraySecuritySettings, compileXrayTransportSettings, populateXrayTransportSettings } from "./protocols.js";

export function compileXraySettings(protocol, security, network, streamSettings, settings, formValues = {}) {
    compileXraySecuritySettings(security, streamSettings, formValues);
    compileXrayTransportSettings(network, streamSettings, formValues);
    if (protocol === "vless" && settings.decryption && settings.decryption !== "none") {
        delete settings.fallbacks;
    }
}

export function populateXraySettings(_protocol, security, network, streamSettings, _settings, formValues = {}) {
    populateXraySecuritySettings(security, streamSettings, formValues);
    populateXrayTransportSettings(network, streamSettings, formValues);
}
