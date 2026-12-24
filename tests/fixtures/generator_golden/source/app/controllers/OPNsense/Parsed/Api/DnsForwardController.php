<?php

namespace OPNsense\Parsed\Api;

use OPNsense\Base\ApiControllerBase;

/**
 * Forwarders for the resolver; the old "Dot" names still work.
 */
class DnsForwardController extends ApiControllerBase
{
    /**
     * List the forwarders
     */
    public function searchForwardAction()
    {
        return ["rows" => []];
    }

    /**
     * Keep the old names working
     */
    public function __call($method, $args)
    {
        if (substr($method, -6) == 'Action') {
            $fn = preg_replace('/Dot/', 'Forward', $method);
            if (method_exists(get_class($this), $fn) && preg_match("/.*dot/i", $method)) {
                return $this->$fn(...$args);
            }
        }
    }
}
