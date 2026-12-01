enum KeyboardPreparation: String {
    case unknown, ready, launchFailed = "launch_failed", noResponse = "no_response", invalidResponse = "invalid_response"
    case framework, client, enumerationAPI = "enumeration_api", identityAPI = "identity_api"
    case brightnessAPI = "brightness_api", hardwareRead = "hardware_read", writeAPI = "write_api"
    case enumeration, identity, brightness
    var failureMessage: String {
        let reason: String
        switch self {
        case .framework, .client: reason = "Keyboard backlight services are unavailable on this Mac."
        case .enumerationAPI, .identityAPI, .brightnessAPI, .hardwareRead, .writeAPI:
            reason = "This macOS version does not expose the required keyboard backlight controls."
        case .enumeration, .identity: reason = "A unique built-in keyboard backlight could not be identified."
        case .brightness: reason = "The original keyboard brightness could not be read safely."
        case .launchFailed: reason = "The keyboard backlight helper could not start."
        case .noResponse: reason = "The keyboard backlight helper did not respond."
        default: reason = "The keyboard backlight helper returned an invalid response."
        }
        return reason + " No display changes were made."
    }
}
