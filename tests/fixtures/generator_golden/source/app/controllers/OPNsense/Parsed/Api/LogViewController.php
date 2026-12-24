<?php

namespace OPNsense\Parsed\Api;

use OPNsense\Base\ApiControllerBase;

/**
 * Log files of every module, served by the name of the action.
 */
class LogViewController extends ApiControllerBase
{
    /**
     * Any action name is a log module; the URL segments after it are the arguments
     */
    public function __call($name, $arguments)
    {
        $module = substr($name, 0, strlen($name) - 6);
        $scope = count($arguments) > 0 ? $arguments[0] : "";
        $action = count($arguments) > 1 ? $arguments[1] : "";
        if ($this->request->isPost() && substr($name, -6) == 'Action') {
            if ($action == "clear") {
                return ["status" => "ok"];
            }
            return $this->backend->run($module, $scope);
        } elseif ($this->request->isGet() && substr($name, -6) == 'Action') {
            if ($action == "export") {
                return $this->stream($module);
            }
        }
        return [];
    }
}
