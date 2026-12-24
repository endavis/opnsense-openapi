<?php

namespace OPNsense\Parsed\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

/**
 * Port forwarding rules, kept in the PortForward model.
 */
class PortForwardController extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'portforward';
    protected static $internalModelClass = 'OPNsense\Parsed\PortForward';

    /**
     * Search the forwarding rules
     */
    public function searchRuleAction()
    {
        return $this->searchBase("rules.rule", ["description", "protocol"], "description");
    }

    /**
     * Fetch one forwarding rule, or the defaults for a new one
     */
    public function getRuleAction($uuid = null)
    {
        return $this->getBase("rule", "rules.rule", $uuid);
    }

    /**
     * Create a forwarding rule
     */
    public function addRuleAction()
    {
        return $this->addBase("rule", "rules.rule");
    }

    /**
     * Change a forwarding rule
     */
    public function setRuleAction($uuid)
    {
        return $this->setBase("rule", "rules.rule", $uuid);
    }

    /**
     * Remove a forwarding rule
     */
    public function delRuleAction($uuid)
    {
        return $this->delBase("rules.rule", $uuid);
    }

    /**
     * Move a rule before another one
     */
    public function moveRuleAction($uuid, $target, $position = "before")
    {
        if ($this->request->isPost()) {
            return ["result" => "moved"];
        }
        return ["result" => "failed"];
    }

    /**
     * Look an address up in the rules
     */
    public function lookupAction()
    {
        $address = $this->request->get('address', 'string');
        $limit = $this->request->get('limit', 'int', 10);
        return ["address" => $address, "limit" => $limit];
    }

    /**
     * Remove every rule at once
     */
    public function flushAction()
    {
        if ($this->request->isPost()) {
            return ["result" => "flushed"];
        }
        return ["result" => "failed"];
    }

    /**
     * Download the rules as they are now
     */
    public function exportAction()
    {
        if ($this->request->isGet()) {
            return ["rules" => []];
        }
        return ["result" => "failed"];
    }

    /**
     * Reload the rules, with no visibility keyword written
     */
    function reloadAction()
    {
        return ["status" => "ok"];
    }

    /**
     * Report whether the rules are loaded
     */
    public function statusAction()
    {
        return ["status" => "ok"];
    }

    /**
     * Not routable
     */
    protected function hiddenAction()
    {
        return [];
    }
}
