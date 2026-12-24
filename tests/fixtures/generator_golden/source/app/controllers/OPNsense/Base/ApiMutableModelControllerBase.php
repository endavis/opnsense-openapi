<?php

namespace OPNsense\Base;

/**
 * Model controller base class: the helpers the actions delegate to.
 */
abstract class ApiMutableModelControllerBase extends ApiControllerBase
{
    protected static $internalModelName = null;
    protected static $internalModelClass = null;

    protected function searchBase($path, $fields = null, $defaultSort = null)
    {
        $phrase = $this->request->get('searchPhrase', 'string', '');
        $grid = new UIModelGrid($this->getModel());
        return $grid->fetchBindRequest($this->request, $fields, $defaultSort);
    }

    protected function getBase($key, $path, $uuid = null)
    {
        return [$key => $this->getModel()->getNodeByReference($path)];
    }

    protected function addBase($key, $path)
    {
        if ($this->request->isPost() && $this->request->hasPost($key)) {
            return $this->save();
        }
        return ["result" => "failed"];
    }

    protected function setBase($key, $path, $uuid)
    {
        if ($this->request->isPost() && $this->request->hasPost($key)) {
            return $this->save();
        }
        return ["result" => "failed"];
    }

    protected function delBase($path, $uuid)
    {
        if ($this->request->isPost()) {
            return $this->save();
        }
        return ["result" => "failed"];
    }

    public function getAction()
    {
        $result = [];
        $result[static::$internalModelName] = $this->getModelNodes();
        return $result;
    }

    public function setAction()
    {
        $result = ["result" => "failed"];
        if ($this->request->isPost() && $this->request->hasPost(static::$internalModelName)) {
            $this->getModel()->setNodes($this->request->getPost(static::$internalModelName));
            return $this->save();
        }
        return $result;
    }
}
